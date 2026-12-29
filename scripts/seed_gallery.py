#!/usr/bin/env python3
import argparse
import datetime as dt
import html
import json
from pathlib import Path

import requests


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Generate a seed gallery (multiple voice variants) via Fish Speech API."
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
    p.add_argument("--text", required=True, help="Text to synthesize")
    p.add_argument(
        "--output-dir",
        default="seed_gallery",
        help="Base output directory (a timestamped subfolder will be created)",
    )
    p.add_argument("--seed-start", type=int, default=1, help="Start seed (inclusive)")
    p.add_argument("--seed-end", type=int, default=20, help="End seed (inclusive)")
    p.add_argument(
        "--seed-list",
        default="",
        help="Comma-separated seeds, overrides seed-start/end if provided",
    )
    p.add_argument("--reference-id", default=None, help="Optional reference ID")
    p.add_argument("--chunk-length", type=int, default=220)
    p.add_argument("--max-new-tokens", type=int, default=512)
    p.add_argument("--top-p", type=float, default=0.72)
    p.add_argument("--repetition-penalty", type=float, default=1.08)
    p.add_argument("--temperature", type=float, default=0.70)
    p.add_argument("--use-memory-cache", choices=["on", "off"], default="on")
    p.add_argument("--timeout", type=int, default=300, help="Request timeout seconds")
    return p.parse_args()


def get_seeds(args: argparse.Namespace) -> list[int]:
    if args.seed_list.strip():
        return [int(s.strip()) for s in args.seed_list.split(",") if s.strip()]
    if args.seed_end < args.seed_start:
        raise ValueError("seed-end must be >= seed-start")
    return list(range(args.seed_start, args.seed_end + 1))


def ensure_api_is_up(health_url: str, timeout: int) -> None:
    try:
        r = requests.get(health_url, timeout=timeout)
    except requests.RequestException as e:
        raise RuntimeError(
            f"Cannot reach API health endpoint ({health_url}). "
            "Start API first with ./scripts/run_api_safe.sh"
        ) from e

    if r.status_code != 200:
        raise RuntimeError(
            f"Health check failed ({health_url}) with status {r.status_code}"
        )


def build_payload(args: argparse.Namespace, seed: int) -> dict:
    payload = {
        "text": args.text,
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
        "seed": seed,
    }
    return payload


def write_html_index(out_dir: Path, items: list[tuple[int, str, str]]) -> None:
    rows = []
    for seed, filename, status in items:
        escaped_file = html.escape(filename)
        escaped_status = html.escape(status)
        if status == "ok":
            audio_html = f'<audio controls preload="none" src="{escaped_file}"></audio>'
        else:
            audio_html = "-"
        rows.append(
            "<tr>"
            f"<td>{seed}</td>"
            f"<td>{audio_html}</td>"
            f"<td>{escaped_status}</td>"
            "</tr>"
        )

    content = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Fish Speech Seed Gallery</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #ccc; padding: 8px; text-align: left; }}
    th {{ background: #f5f5f5; }}
    audio {{ width: 360px; max-width: 100%; }}
    code {{ background: #f0f0f0; padding: 2px 4px; }}
  </style>
</head>
<body>
  <h1>Fish Speech Seed Gallery</h1>
  <p>Listen and pick your favorite seed.</p>
  <table>
    <thead>
      <tr><th>Seed</th><th>Audio</th><th>Status</th></tr>
    </thead>
    <tbody>
      {"".join(rows)}
    </tbody>
  </table>
</body>
</html>
"""
    (out_dir / "index.html").write_text(content, encoding="utf-8")


def main() -> int:
    args = parse_args()
    seeds = get_seeds(args)

    ensure_api_is_up(args.health_url, timeout=args.timeout)

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.output_dir) / f"run_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Save run config for reproducibility
    (out_dir / "config.json").write_text(
        json.dumps(
            {
                "api_url": args.api_url,
                "health_url": args.health_url,
                "text": args.text,
                "reference_id": args.reference_id,
                "chunk_length": args.chunk_length,
                "max_new_tokens": args.max_new_tokens,
                "top_p": args.top_p,
                "repetition_penalty": args.repetition_penalty,
                "temperature": args.temperature,
                "use_memory_cache": args.use_memory_cache,
                "seeds": seeds,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    items: list[tuple[int, str, str]] = []
    print(f"[INFO] Generating {len(seeds)} samples into: {out_dir}")
    for i, seed in enumerate(seeds, start=1):
        payload = build_payload(args, seed=seed)
        filename = f"seed_{seed}.wav"
        out_file = out_dir / filename
        try:
            r = requests.post(args.api_url, json=payload, timeout=args.timeout)
            if r.status_code == 200 and r.content:
                out_file.write_bytes(r.content)
                status = "ok"
            else:
                status = f"http_{r.status_code}"
            print(f"[{i}/{len(seeds)}] seed={seed} -> {status}")
        except Exception as e:
            status = f"error: {type(e).__name__}"
            print(f"[{i}/{len(seeds)}] seed={seed} -> {status}")
        items.append((seed, filename, status))

    write_html_index(out_dir, items)
    ok_count = sum(1 for _, _, s in items if s == "ok")
    print(f"[DONE] {ok_count}/{len(items)} generated.")
    print(f"[DONE] Open: {out_dir / 'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
