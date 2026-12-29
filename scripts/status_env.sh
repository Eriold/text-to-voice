#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "== GPU =="
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || true

echo
echo "== Python Env =="
if [ ! -x .venv/bin/python ]; then
  echo "MISSING .venv/bin/python"
else
  .venv/bin/python - <<'PY'
import torch
print("torch:", torch.__version__)
print("cuda available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("device:", torch.cuda.get_device_name(0))
    print("vram_mb:", torch.cuda.get_device_properties(0).total_memory // (1024 * 1024))
PY
fi

echo
echo "== Weights =="
for f in checkpoints/openaudio-s1-mini/model.pth checkpoints/openaudio-s1-mini/codec.pth; do
  if [ -f "$f" ]; then
    echo "OK $f"
  else
    echo "MISS $f"
  fi
done
