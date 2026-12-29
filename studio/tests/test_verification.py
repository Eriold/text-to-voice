import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

import io
import soundfile as sf
from studio.tests.test_studio import wav as silent_wav


def wav():
    stream = io.BytesIO()
    sf.write(stream, [.1, -.1] * 4000, 8000, format='WAV')
    return stream.getvalue()


class VerificationTests(unittest.TestCase):
    def test_mismatched_worker_response_is_rejected_and_closed(self):
        from studio.server.verification import TextVerifier
        verifier = TextVerifier.__new__(TextVerifier)
        verifier.log = io.StringIO()
        verifier.process = SimpleNamespace(stdin=io.StringIO(), stdout=io.StringIO('{"id":"old-request","matched":true}\n'), poll=lambda: 0)
        with patch('studio.server.verification.select.select', return_value=([verifier.process.stdout], [], [])):
            with self.assertRaisesRegex(RuntimeError, 'otra solicitud'):
                verifier.check(Path('audio.wav'), 'Texto nuevo')
        self.assertTrue(verifier.process.stdout.closed)

    def test_worker_timeout_closes_protocol_before_next_job(self):
        from studio.server.verification import TextVerifier
        verifier = TextVerifier.__new__(TextVerifier)
        verifier.log = io.StringIO()
        verifier.process = SimpleNamespace(stdin=io.StringIO(), stdout=io.StringIO(), poll=lambda: 0)
        with patch('studio.server.verification.select.select', return_value=([], [], [])), patch('studio.server.verification.time.monotonic', side_effect=[0, 181]):
            with self.assertRaisesRegex(RuntimeError, 'tiempo'):
                verifier.check(Path('audio.wav'), 'Texto nuevo')
        self.assertTrue(verifier.process.stdin.closed)

    def test_retry_changes_seed_and_saves_failed_attempt(self):
        from studio.server.verification import synthesize_checked
        seeds = []
        class Engine:
            def synthesize(self, text, audio, transcript, seed=12345):
                seeds.append(seed)
                return wav()
        class Verifier:
            def check(self, path, text, cancelled):
                return {'matched': len(seeds) > 1, 'transcript': 'parcial' if len(seeds) == 1 else text}
        with tempfile.TemporaryDirectory() as directory:
            audio, attempts = synthesize_checked(Engine(), Verifier(), 'Texto completo.', b'ref', 'ref', Path(directory), lambda: False)
            self.assertEqual(seeds, [12345, 12346])
            self.assertEqual(len(attempts), 2)
            self.assertTrue((Path(directory) / 'attempt-1.wav').exists())
            self.assertEqual(audio, wav())

    def test_unverified_audio_never_returns_as_success(self):
        from studio.server.verification import synthesize_checked
        class Engine:
            def synthesize(self, *args, **kwargs): return wav()
        class Verifier:
            def check(self, path, text, cancelled): return {'matched': False, 'transcript': 'faltan palabras'}
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, 'comprobar'):
                synthesize_checked(Engine(), Verifier(), 'Texto completo.', b'ref', 'ref', Path(directory), lambda: False)
            self.assertTrue((Path(directory) / 'report.json').exists())

    def test_cancellation_prevents_synthesis(self):
        from studio.server.verification import synthesize_checked
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(InterruptedError):
                synthesize_checked(None, None, 'Texto', b'', '', Path(directory), lambda: True)

    def test_silence_is_rejected_before_asr(self):
        from studio.server.verification import synthesize_checked
        class Engine:
            def synthesize(self, *args, **kwargs): return silent_wav()
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                synthesize_checked(Engine(), None, 'Hola.', b'', '', Path(directory), lambda: False)

    def test_nonverbal_is_explicitly_not_text_verified(self):
        from studio.server.verification import synthesize_checked
        class Engine:
            def synthesize(self, *args, **kwargs): return wav()
        with tempfile.TemporaryDirectory() as directory:
            _, attempts = synthesize_checked(Engine(), None, '(laughing)', b'', '', Path(directory), lambda: False)
            self.assertIsNone(attempts[-1]['matched'])
            self.assertEqual(attempts[-1]['reason'], 'nonverbal_not_checked')
