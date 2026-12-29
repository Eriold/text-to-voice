import io
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import soundfile as sf

from studio.background import ReferenceCache, paced
from studio.server.service import Engine, Settings
from studio.stop import checked_pid


class BackgroundTests(unittest.TestCase):
    def test_stop_refuses_foreign_pid_and_active_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / 'studio/.data'
            data.mkdir(parents=True)
            (data / 'studio.lock').write_text('123')
            proc = root / 'proc'
            process = proc / '123'
            process.mkdir(parents=True)
            (process / 'cwd').symlink_to(root, target_is_directory=True)
            (process / 'cmdline').write_bytes(b'python\0unrelated\0')
            with self.assertRaisesRegex(RuntimeError, 'PID'):
                checked_pid(root, proc)
            (process / 'cmdline').write_bytes(b'python\0-m\0studio.run\0')
            jobs = data / 'jobs/example'
            jobs.mkdir(parents=True)
            (jobs / 'job.json').write_text('{"status":"running"}')
            with self.assertRaisesRegex(RuntimeError, 'activos'):
                checked_pid(root, proc)
            (jobs / 'job.json').write_text('{"status":"done"}')
            self.assertEqual(checked_pid(root, proc), 123)

    def test_reference_transcript_change_cannot_reuse_old_text(self):
        cache = ReferenceCache(limit=2)
        encoded = []
        def encode(audio):
            encoded.append(audio)
            return len(encoded)
        a = SimpleNamespace(audio=b'voice', text='first')
        b = SimpleNamespace(audio=b'voice', text='corrected')
        self.assertEqual(cache.load([a], 'on', encode), ([1], ['first']))
        self.assertEqual(cache.load([a], 'on', encode), ([1], ['first']))
        self.assertEqual(cache.load([b], 'on', encode), ([2], ['corrected']))
        self.assertEqual(len(encoded), 2)

    def test_reference_cache_is_bounded_and_off_reencodes(self):
        cache = ReferenceCache(limit=1)
        calls = []
        def encode(audio):
            calls.append(audio)
            return len(calls)
        a = SimpleNamespace(audio=b'a', text='A')
        b = SimpleNamespace(audio=b'b', text='B')
        cache.load([a], 'on', encode)
        cache.load([b], 'on', encode)
        self.assertEqual(cache.load([a], 'on', encode)[0], [3])
        self.assertEqual(cache.load([a], 'off', encode)[0], [4])

    def test_pacing_waits_after_gpu_completion_without_changing_result(self):
        events = []
        times = iter([10, 10.09])
        result = object()
        decode = paced(lambda: result, .45, lambda: events.append('sync'), lambda: next(times), lambda delay: events.append(delay))
        self.assertIs(decode(), result)
        self.assertEqual(events[0], 'sync')
        self.assertAlmostEqual(events[1], .11)

    def test_regular_studio_keeps_cache_off_background_opts_in(self):
        audio = io.BytesIO()
        sf.write(audio, [0.0] * 100, 24000, format='WAV')
        for background in [False, True]:
            with self.subTest(background=background), patch('studio.server.service.requests.post') as post:
                post.return_value = SimpleNamespace(status_code=200, content=audio.getvalue())
                Engine(Settings(background=background)).synthesize('hello', b'reference', 'voice')
                self.assertEqual(post.call_args.kwargs['json']['use_memory_cache'], 'on' if background else 'off')


if __name__ == '__main__':
    unittest.main()
