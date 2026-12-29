"""Optional local ASR gate; never treats a playable WAV as proof of fidelity."""
import json
import io
import re
import select
import subprocess
import time
import uuid
from pathlib import Path
import numpy as np
import soundfile as sf
from studio.server.domain import CATALOG, SOUNDS

ROOT = Path(__file__).resolve().parents[2]


class TextVerifier:
    def __init__(self, data: Path):
        python = data / 'asr-venv/bin/python'
        if not python.is_file():
            raise RuntimeError('Falta el entorno de verificación. Consulta studio/README.md: VerifyText.')
        self.log = (data / 'verification-worker.log').open('a', encoding='utf-8')
        self.process = subprocess.Popen(
            [str(python), '-B', '-u', '-m', 'studio.asr_worker', str(data / 'cache/asr')],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
            text=True, encoding='utf-8', bufsize=1)

    def check(self, path: Path, text: str, cancelled=lambda: False) -> dict:
        request_id = uuid.uuid4().hex
        try:
            self.process.stdin.write(json.dumps({'id': request_id, 'path': str(path.resolve()), 'text': text}) + '\n')
            self.process.stdin.flush()
            deadline = time.monotonic() + 180
            while not select.select([self.process.stdout], [], [], 1)[0]:
                if cancelled():
                    raise InterruptedError('Comprobación cancelada.')
                if time.monotonic() > deadline:
                    raise RuntimeError('La comprobación de texto superó el tiempo de espera.')
            result = json.loads(self.process.stdout.readline())
            if result.get('id') != request_id:
                raise RuntimeError('El verificador devolvió una respuesta de otra solicitud.')
            if 'error' in result:
                raise RuntimeError('Falló la comprobación local: ' + result['error'])
            return result
        except InterruptedError:
            self.close()
            raise
        except (OSError, ValueError) as exc:
            self.close()
            raise RuntimeError('El verificador no respondió correctamente. Revisa verification-worker.log.') from exc
        except RuntimeError:
            self.close()
            raise

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=10)
        self.log.close()
        if self.process.stdin:
            self.process.stdin.close()
        if self.process.stdout:
            self.process.stdout.close()


def synthesize_checked(engine, verifier, text, audio, transcript, directory: Path, cancelled):
    directory.mkdir(parents=True, exist_ok=True)
    attempts = []
    known = {f'({tag})' for group in CATALOG for tag, _ in group['items']}
    remaining = re.sub(r'\([^()]*\)', lambda m: '' if m[0] in known else m[0], text)
    sound_only = not re.search(r'\w', remaining) and any(tag in text for tag in SOUNDS)
    for index, seed in enumerate((12345, 12346, 42, 777), 1):
        if cancelled():
            raise InterruptedError('Generación cancelada.')
        blob = engine.synthesize(text, audio, transcript, seed=seed)
        path = directory / f'attempt-{index}.wav'
        path.write_bytes(blob)
        if cancelled():
            raise InterruptedError('Generación cancelada.')
        samples, _ = sf.read(io.BytesIO(blob), dtype='float32')
        if not samples.size or np.max(np.abs(samples)) < 1e-5:
            result = {'matched': False, 'transcript': '', 'reason': 'silent_audio'}
        elif sound_only:
            result = {'matched': None, 'transcript': '', 'reason': 'nonverbal_not_checked'}
        else:
            result = verifier.check(path, text, cancelled)
        attempts.append({'seed': seed, **result})
        (directory / 'report.json').write_text(json.dumps({'text': text, 'attempts': attempts}, ensure_ascii=False, indent=2), encoding='utf-8')
        if result.get('matched') is True or result.get('reason') == 'nonverbal_not_checked':
            return blob, attempts
    raise RuntimeError('No se pudo comprobar todo el texto de un fragmento tras cuatro intentos. '
                       'No se publica como completo; revisa nombres, abreviaturas o la referencia de voz.')
