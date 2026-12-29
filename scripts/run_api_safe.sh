#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -f checkpoints/openaudio-s1-mini/model.pth ] || [ ! -f checkpoints/openaudio-s1-mini/codec.pth ]; then
  echo "[ERROR] Model weights are missing."
  echo "Run: ./scripts/download_model.sh"
  exit 1
fi

export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

echo "[INFO] Starting API server at http://127.0.0.1:8080"
exec .venv/bin/python -m tools.api_server \
  --listen 127.0.0.1:8080 \
  --llama-checkpoint-path checkpoints/openaudio-s1-mini \
  --decoder-checkpoint-path checkpoints/openaudio-s1-mini/codec.pth \
  --decoder-config-name modded_dac_vq \
  --device cuda \
  --half
