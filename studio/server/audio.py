"""Studio audio assembly; original engine segments remain available for diagnosis."""
import io
from contextlib import ExitStack
from pathlib import Path

import numpy as np
import soundfile as sf

from studio.server.domain import pause_after_ms


def write_narration_audio(blobs: list[bytes], texts: list[str], output: Path, segments: Path):
    if not blobs or len(blobs) != len(texts):
        raise ValueError('Se necesita un audio por fragmento de texto.')
    output.parent.mkdir(parents=True, exist_ok=True)
    segments.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        writer = None
        for i, (blob, text) in enumerate(zip(blobs, texts)):
            audio, rate = sf.read(io.BytesIO(blob), dtype='float32', always_2d=True)
            if not len(audio):
                raise ValueError('El fragmento de audio está vacío.')
            if writer is None:
                writer = stack.enter_context(sf.SoundFile(
                    str(output), mode='w', samplerate=rate, channels=audio.shape[1],
                    subtype='PCM_16', format='WAV'))
            elif rate != writer.samplerate or audio.shape[1] != writer.channels:
                raise ValueError('Los fragmentos tienen formatos de audio incompatibles.')
            (segments / f'{i + 1:04d}.wav').write_bytes(blob)
            # Five milliseconds, no trimming or overlap of spoken samples.
            # Limit the ramps to disjoint halves for exceptionally short clips.
            size = min(max(1, round(rate * .005)), len(audio) // 2)
            if size:
                ramp = np.linspace(0, 1, size, dtype=np.float32)[:, None]
                audio[:size] *= ramp
                audio[-size:] *= ramp[::-1]
            writer.write(audio)
            if i < len(blobs) - 1:
                frames = int(rate * pause_after_ms(text) / 1000)
                writer.write(np.zeros((frames, audio.shape[1]), dtype=np.float32))
