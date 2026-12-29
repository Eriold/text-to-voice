"""Only for browser tests: deterministic audio without loading a GPU model."""
import tempfile
from pathlib import Path

import uvicorn

from studio.server.app import create_app
from studio.server.service import ROOT, Settings, Studio
from studio.tests.test_studio import FakeEngine, wav

if __name__ == "__main__":
    scratch = ROOT / "studio/.data"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="e2e-", dir=scratch) as directory:
        root = Path(directory)
        voice = root / "training/neutra"
        voice.mkdir(parents=True)
        (voice / "voice.wav").write_bytes(wav())
        (voice / "text.txt").write_text("Hola, esta es una referencia.", encoding="utf-8")
        studio = Studio(Settings(data_dir=root / "data", training_dir=root / "training", access_code="e2e-password"), engine=FakeEngine())
        uvicorn.run(create_app(studio), host="127.0.0.1", port=8091)
