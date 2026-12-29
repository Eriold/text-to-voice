#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export PATH="$HOME/.local/bin:$PATH"

mkdir -p checkpoints/openaudio-s1-mini references

if ! command -v hf >/dev/null 2>&1; then
  echo "[ERROR] Command \"hf\" not found."
  echo "Install it with: uv tool install \"huggingface_hub[cli]\""
  exit 1
fi

echo "[INFO] Trying Hugging Face: fishaudio/openaudio-s1-mini..."
set +e
hf download fishaudio/openaudio-s1-mini --local-dir checkpoints/openaudio-s1-mini
status=$?
set -e

if [ $status -ne 0 ] && [ -x .venv/bin/modelscope ]; then
  echo "[WARN] Hugging Face download failed. Trying ModelScope mirror..."
  set +e
  .venv/bin/modelscope download --model fishaudio/s1-mini --local_dir checkpoints/openaudio-s1-mini
  status=$?
  set -e
fi

if [ ! -f checkpoints/openaudio-s1-mini/model.pth ] || [ ! -f checkpoints/openaudio-s1-mini/codec.pth ]; then
  cat <<'MSG'
[ERROR] Could not download model weights.

Options:
1) Hugging Face (gated):
   - Open: https://huggingface.co/fishaudio/openaudio-s1-mini
   - Accept terms
   - Login: hf auth login
   - Retry: ./scripts/download_model.sh

2) ModelScope mirror:
   - Retry: uv run modelscope download --model fishaudio/s1-mini --local_dir checkpoints/openaudio-s1-mini
MSG
  exit ${status:-1}
fi

echo "[OK] Weights are ready in checkpoints/openaudio-s1-mini"
