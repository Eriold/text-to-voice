"""Opt-in regression smoke test against the real, unchanged API on port 8080."""
import io
import json
import time

import requests
import soundfile as sf

from studio.server.service import ROOT


if __name__ == "__main__":
    base = "http://127.0.0.1:8080"
    health = requests.get(base + "/v1/health", timeout=10)
    health.raise_for_status()
    before = requests.get(base + "/v1/references/list", params={"format": "json"}, timeout=10)
    before.raise_for_status()
    start = time.monotonic()
    response = requests.post(base + "/v1/tts", json={"text": "La API original sigue disponible.", "format": "wav", "streaming": False, "max_new_tokens": 200, "chunk_length": 100, "seed": 12345}, timeout=180)
    response.raise_for_status()
    info = sf.info(io.BytesIO(response.content))
    assert info.frames > 0 and info.format == "WAV"
    after = requests.get(base + "/v1/references/list", params={"format": "json"}, timeout=10)
    assert before.json() == after.json()
    out = ROOT / "studio/.data/verification"
    out.mkdir(exist_ok=True)
    (out / "original-api.wav").write_bytes(response.content)
    report = {"health": health.status_code, "tts": response.status_code, "audio_seconds": info.duration, "elapsed_seconds": round(time.monotonic() - start, 2), "references_unchanged": True}
    (out / "original-api.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
