#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -d .venv ]; then
  echo "[ERROR] .venv not found."
  echo "Run: uv sync --python 3.12 --extra cu126 --link-mode hardlink"
  exit 1
fi

if [ ! -f checkpoints/openaudio-s1-mini/model.pth ] || [ ! -f checkpoints/openaudio-s1-mini/codec.pth ]; then
  echo "[ERROR] Model weights are missing."
  echo "Run: ./scripts/download_model.sh"
  exit 1
fi

export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

echo "[INFO] Starting WebUI (safe mode for 8GB VRAM)..."
exec .venv/bin/python -m tools.run_webui \
  --llama-checkpoint-path checkpoints/openaudio-s1-mini \
  --decoder-checkpoint-path checkpoints/openaudio-s1-mini/codec.pth \
  --decoder-config-name modded_dac_vq \
  --device cuda \
  --half
