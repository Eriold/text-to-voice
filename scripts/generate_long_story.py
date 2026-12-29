#!/usr/bin/env python3
import argparse
import datetime as dt
import io
import json
import re
from pathlib import Path

import numpy as np
import requests
import soundfile as sf


AUDIO_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac", ".wma"}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=(
            "Generate long-form TTS automatically: split long text, synthesize by chunks, "
            "and merge into one output WAV."
        )
    )
    p.add_argument(
        "--story-file",
        required=True,
        help="Path to the long story text file (.txt)",
    )
    p.add_argument(
        "--reference-id",
        required=True,
        help="Reference voice ID (folder name used by Fish Speech references)",
    )
    p.add_argument(
        "--training-dir",
        default="",
        help=(
            "Optional path to training/reference folder. "
            "If reference-id does not exist, this folder is used to upload it."
        ),
    )
    p.add_argument(
        "--api-url",
        default="http://127.0.0.1:8080/v1/tts",
        help="TTS endpoint URL",
    )
    p.add_argument(
        "--health-url",
        default="http://127.0.0.1:8080/v1/health",
        help="Health endpoint URL",
    )
    p.add_argument(
        "--output-file",
        default="",
        help="Final output WAV path. If omitted, a timestamped file is created.",
    )
    p.add_argument(
        "--output-dir",
        default="outputs/long_story",
        help="Output directory used when --output-file is omitted",
    )

    p.add_argument("--max-chars", type=int, default=260, help="Target max chars/chunk")
    p.add_argument("--min-chars", type=int, default=80, help="Min chars for fallback split")
    p.add_argument(
        "--max-sentences-per-chunk",
        type=int,
        default=1,
        help=(
            "Maximum sentence units per chunk. "
            "Use 1 for highest text fidelity (recommended for long stories)."
        ),
    )
    p.add_argument(
        "--split-on-commas",
        action="store_true",
        help=(
            "Split input text by comma/newline items and synthesize each item as a chunk. "
            "Useful for numeric lists like: 271,148,284."
        ),
    )
    p.add_argument("--pause-ms", type=int, default=220, help="Pause between chunks in ms")

    p.add_argument("--chunk-length", type=int, default=120)
    p.add_argument("--max-new-tokens", type=int, default=380)
    p.add_argument("--top-p", type=float, default=0.75)
    p.add_argument("--repetition-penalty", type=float, default=1.12)
    p.add_argument("--temperature", type=float, default=0.72)
    p.add_argument("--seed", type=int, default=12345)
    p.add_argument("--use-memory-cache", choices=["on", "off"], default="on")
    p.add_argument("--timeout", type=int, default=300, help="HTTP timeout seconds")

    return p.parse_args()


def endpoint_base_from_health(health_url: str) -> str:
    token = "/v1/health"
    if health_url.endswith(token):
        return health_url[: -len(token)]
    return health_url.rsplit("/v1", 1)[0]


def ensure_api_up(health_url: str, timeout: int) -> None:
    try:
        r = requests.get(health_url, timeout=timeout)
    except requests.RequestException as e:
        raise RuntimeError(
            f"No se pudo alcanzar el API ({health_url}). "
            "Inicia primero con ./scripts/run_api_safe.sh"
        ) from e

    if r.status_code != 200:
        raise RuntimeError(
            f"Health check fallido ({health_url}) con status {r.status_code}"
        )


def find_reference_assets(training_dir: Path) -> tuple[Path, Path]:
    if not training_dir.exists() or not training_dir.is_dir():
        raise FileNotFoundError(f"No existe la carpeta de entrenamiento: {training_dir}")

    audio_candidates = sorted(
        p for p in training_dir.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS
    )
    if not audio_candidates:
        raise FileNotFoundError(
            f"No encontré audio en {training_dir} (soportados: {', '.join(sorted(AUDIO_EXTS))})"
        )

    preferred_text = training_dir / "text.txt"
    if preferred_text.exists():
        text_file = preferred_text
    else:
        lab_candidates = sorted(
            p for p in training_dir.iterdir() if p.is_file() and p.suffix.lower() == ".lab"
        )
        txt_candidates = sorted(
            p
            for p in training_dir.iterdir()
            if p.is_file() and p.suffix.lower() == ".txt"
        )
        if lab_candidates:
            text_file = lab_candidates[0]
        elif txt_candidates:
            text_file = txt_candidates[0]
        else:
            raise FileNotFoundError(
                f"No encontré texto de referencia en {training_dir} (text.txt / *.lab / *.txt)"
            )

    return audio_candidates[0], text_file


def read_text_file(path: Path) -> str:
    content = path.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError(f"Archivo vacío: {path}")
    return content


def list_references(base_url: str, timeout: int) -> set[str]:
    url = f"{base_url}/v1/references/list"
    r = requests.get(url, params={"format": "json"}, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(
            f"No pude listar referencias ({url}), status={r.status_code}: {r.text[:300]}"
        )
    data = r.json()
    if not data.get("success", False):
        raise RuntimeError(f"Respuesta inesperada listando referencias: {data}")
    return set(data.get("reference_ids", []))


def add_reference(
    base_url: str, reference_id: str, audio_file: Path, text: str, timeout: int
) -> None:
    url = f"{base_url}/v1/references/add"
    mime = "audio/wav" if audio_file.suffix.lower() == ".wav" else "application/octet-stream"
    with audio_file.open("rb") as fh:
        files = {"audio": (audio_file.name, fh, mime)}
        data = {"id": reference_id, "text": text}
        r = requests.post(
            url,
            data=data,
            files=files,
            params={"format": "json"},
            timeout=timeout,
        )

    if r.status_code in (200, 409):
        return

    detail = r.text[:400]
    raise RuntimeError(
        f"No pude registrar referencia '{reference_id}', status={r.status_code}: {detail}"
    )


def ensure_reference(
    base_url: str,
    reference_id: str,
    training_dir: Path | None,
    timeout: int,
) -> None:
    existing = list_references(base_url, timeout=timeout)
    if reference_id in existing:
        print(f"[INFO] Reference ID existente: {reference_id}")
        return

    if training_dir is None:
        raise RuntimeError(
            f"Reference ID '{reference_id}' no existe y no diste --training-dir para crearlo."
        )

    audio_file, text_file = find_reference_assets(training_dir)
    ref_text = read_text_file(text_file)
    print(
        f"[INFO] Registrando referencia '{reference_id}' desde {audio_file.name} + {text_file.name}"
    )
    add_reference(
        base_url=base_url,
        reference_id=reference_id,
        audio_file=audio_file,
        text=ref_text,
        timeout=timeout,
    )


def normalize_story_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def split_hard(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    for part in re.split(r"(?<=[,;:])\s+", text):
        part = part.strip()
        if not part:
            continue
        if len(part) <= max_chars:
            pieces.append(part)
            continue

        words = part.split()
        cur = ""
        for w in words:
            candidate = (cur + " " + w).strip() if cur else w
            if len(candidate) <= max_chars:
                cur = candidate
            else:
                if cur:
                    pieces.append(cur)
                if len(w) > max_chars:
                    for i in range(0, len(w), max_chars):
                        pieces.append(w[i : i + max_chars])
                    cur = ""
                else:
                    cur = w
        if cur:
            pieces.append(cur)

    return [p for p in pieces if p]


def split_story(text: str, max_chars: int, max_sentences_per_chunk: int) -> list[str]:
    if max_sentences_per_chunk < 1:
        raise ValueError("--max-sentences-per-chunk debe ser >= 1")

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []

    for para in paragraphs:
        sentences = [
            s.strip()
            for s in re.split(r"(?<=[\.\!\?\u2026])\s+", para)
            if s.strip()
        ]
        if not sentences:
            sentences = [para]

        # Build sentence units first. Long sentences are further split by punctuation/length.
        units: list[str] = []
        for sentence in sentences:
            units.extend(
                u.strip() for u in split_hard(sentence, max_chars=max_chars) if u.strip()
            )

        current_units: list[str] = []
        for unit in units:
            candidate = " ".join(current_units + [unit]).strip()
            exceeds_chars = len(candidate) > max_chars
            exceeds_units = len(current_units) >= max_sentences_per_chunk

            if current_units and (exceeds_chars or exceeds_units):
                chunks.append(" ".join(current_units).strip())
                current_units = [unit]
            else:
                current_units.append(unit)

        if current_units:
            chunks.append(" ".join(current_units).strip())

    return chunks


def split_comma_items(text: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,\n]+", text) if item.strip()]


def pick_split_index(text: str) -> int:
    mid = len(text) // 2
    separators = set(".!?;:,\n ")
    max_radius = max(mid, len(text) - mid - 1)

    for radius in range(max_radius):
        left = mid - radius
        right = mid + radius
        if left > 0 and left < len(text) - 1 and text[left] in separators:
            return left + 1
        if right > 0 and right < len(text) - 1 and text[right] in separators:
            return right + 1

    return mid


def tts_payload(args: argparse.Namespace, text: str) -> dict:
    return {
        "text": text,
        "reference_id": args.reference_id,
        "references": [],
        "format": "wav",
        "max_new_tokens": args.max_new_tokens,
        "chunk_length": args.chunk_length,
        "top_p": args.top_p,
        "repetition_penalty": args.repetition_penalty,
        "temperature": args.temperature,
        "streaming": False,
        "use_memory_cache": args.use_memory_cache,
        "seed": args.seed,
    }


def synthesize_with_fallback(
    args: argparse.Namespace,
    text: str,
    min_chars: int,
    depth: int = 0,
    max_depth: int = 5,
) -> list[bytes]:
    payload = tts_payload(args, text=text)
    try:
        r = requests.post(args.api_url, json=payload, timeout=args.timeout)
    except requests.RequestException as e:
        if len(text) <= min_chars or depth >= max_depth:
            raise RuntimeError(f"Fallo HTTP sin margen para dividir: {e}") from e
        split_idx = pick_split_index(text)
        left, right = text[:split_idx].strip(), text[split_idx:].strip()
        if not left or not right:
            raise RuntimeError(f"Fallo HTTP y no pude dividir texto: {e}") from e
        return synthesize_with_fallback(args, left, min_chars, depth + 1, max_depth) + synthesize_with_fallback(
            args, right, min_chars, depth + 1, max_depth
        )

    if r.status_code == 200 and r.content:
        return [r.content]

    if len(text) <= min_chars or depth >= max_depth:
        detail = r.text[:400]
        raise RuntimeError(
            f"Fallo TTS status={r.status_code} sin margen para dividir. Texto='{text[:120]}...' Detalle={detail}"
        )

    split_idx = pick_split_index(text)
    left, right = text[:split_idx].strip(), text[split_idx:].strip()
    if not left or not right:
        detail = r.text[:400]
        raise RuntimeError(
            f"Fallo TTS status={r.status_code} y no pude dividir texto. Detalle={detail}"
        )

    return synthesize_with_fallback(args, left, min_chars, depth + 1, max_depth) + synthesize_with_fallback(
        args, right, min_chars, depth + 1, max_depth
    )


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def write_merged_audio(
    blobs_by_chunk: list[list[bytes]],
    output_file: Path,
    segments_dir: Path,
    pause_ms: int,
) -> None:
    segments_dir.mkdir(parents=True, exist_ok=True)
    ensure_parent(output_file)

    writer: sf.SoundFile | None = None
    output_sr = None
    output_channels = None
    seg_count = 0

    try:
        for chunk_idx, chunk_blobs in enumerate(blobs_by_chunk, start=1):
            for blob in chunk_blobs:
                seg_count += 1
                seg_file = segments_dir / f"{seg_count:04d}.wav"
                seg_file.write_bytes(blob)

                audio, sr = sf.read(io.BytesIO(blob), dtype="float32", always_2d=True)
                channels = audio.shape[1]
                if writer is None:
                    output_sr = sr
                    output_channels = channels
                    writer = sf.SoundFile(
                        str(output_file),
                        mode="w",
                        samplerate=output_sr,
                        channels=output_channels,
                        subtype="PCM_16",
                        format="WAV",
                    )
                elif sr != output_sr or channels != output_channels:
                    raise RuntimeError(
                        f"Formato inconsistente: seg={seg_file.name}, sr={sr}, ch={channels}, "
                        f"esperado sr={output_sr}, ch={output_channels}"
                    )

                writer.write(audio)

            is_last_chunk = chunk_idx == len(blobs_by_chunk)
            if not is_last_chunk and pause_ms > 0 and writer is not None:
                silence_samples = int((pause_ms / 1000.0) * output_sr)
                if silence_samples > 0:
                    silence = np.zeros((silence_samples, output_channels), dtype=np.float32)
                    writer.write(silence)
    finally:
        if writer is not None:
            writer.close()


def resolve_output_paths(args: argparse.Namespace) -> tuple[Path, Path, Path]:
    if args.output_file:
        output_file = Path(args.output_file)
        run_dir = output_file.parent
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        segments_dir = run_dir / f"{output_file.stem}_segments_{stamp}"
    else:
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = Path(args.output_dir) / f"run_{stamp}"
        output_file = run_dir / "story.wav"
        segments_dir = run_dir / "segments"

    run_dir.mkdir(parents=True, exist_ok=True)
    return output_file, run_dir, segments_dir


def main() -> int:
    args = parse_args()

    ensure_api_up(args.health_url, timeout=args.timeout)
    base_url = endpoint_base_from_health(args.health_url)

    training_dir = Path(args.training_dir) if args.training_dir.strip() else None
    ensure_reference(
        base_url=base_url,
        reference_id=args.reference_id,
        training_dir=training_dir,
        timeout=args.timeout,
    )

    story_path = Path(args.story_file)
    story_text = normalize_story_text(read_text_file(story_path))
    if args.split_on_commas:
        chunks = split_comma_items(story_text)
    else:
        chunks = split_story(
            story_text,
            max_chars=args.max_chars,
            max_sentences_per_chunk=args.max_sentences_per_chunk,
        )
    if not chunks:
        raise RuntimeError("No se pudieron generar chunks del texto.")

    output_file, run_dir, segments_dir = resolve_output_paths(args)
    (run_dir / "chunks.json").write_text(
        json.dumps(
            {
                "story_file": str(story_path),
                "reference_id": args.reference_id,
                "chunk_count": len(chunks),
                "max_chars": args.max_chars,
                "max_sentences_per_chunk": args.max_sentences_per_chunk,
                "chunks": chunks,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (run_dir / "config.json").write_text(
        json.dumps(
            {
                "api_url": args.api_url,
                "health_url": args.health_url,
                "reference_id": args.reference_id,
                "training_dir": str(training_dir) if training_dir else "",
                "output_file": str(output_file),
                "max_chars": args.max_chars,
                "min_chars": args.min_chars,
                "max_sentences_per_chunk": args.max_sentences_per_chunk,
                "split_on_commas": args.split_on_commas,
                "pause_ms": args.pause_ms,
                "chunk_length": args.chunk_length,
                "max_new_tokens": args.max_new_tokens,
                "top_p": args.top_p,
                "repetition_penalty": args.repetition_penalty,
                "temperature": args.temperature,
                "seed": args.seed,
                "use_memory_cache": args.use_memory_cache,
                "timeout": args.timeout,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"[INFO] Story chunks: {len(chunks)}")
    print(f"[INFO] Output: {output_file}")

    blobs_by_chunk: list[list[bytes]] = []
    for i, chunk in enumerate(chunks, start=1):
        print(f"[{i}/{len(chunks)}] Generando chunk ({len(chunk)} chars)...")
        blobs = synthesize_with_fallback(
            args=args,
            text=chunk,
            min_chars=args.min_chars,
        )
        blobs_by_chunk.append(blobs)

    write_merged_audio(
        blobs_by_chunk=blobs_by_chunk,
        output_file=output_file,
        segments_dir=segments_dir,
        pause_ms=args.pause_ms,
    )

    print("[DONE] Audio largo generado correctamente.")
    print(f"[DONE] WAV final: {output_file}")
    print(f"[DONE] Segmentos: {segments_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
