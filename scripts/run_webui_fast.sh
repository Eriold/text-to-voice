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

echo "[INFO] Starting WebUI (fast mode, uses torch.compile)..."
echo "[INFO] First run is slower due to kernel compilation."
exec .venv/bin/python -m tools.run_webui \
  --llama-checkpoint-path checkpoints/openaudio-s1-mini \
  --decoder-checkpoint-path checkpoints/openaudio-s1-mini/codec.pth \
  --decoder-config-name modded_dac_vq \
  --device cuda \
  --half \
  --compile
