#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] Install Python 3.10 or newer first."
  exit 1
fi
python3 - <<'PY'
import sys
if sys.version_info < (3, 10):
    raise SystemExit("[ERROR] Python 3.10 or newer is required.")
PY

system_packages=(
  build-essential pkg-config python3-dev python3-venv python3-pip ffmpeg libsndfile1
  libsndfile1-dev portaudio19-dev libsox-dev libsox-fmt-all libgl1
  libglib2.0-0 libsm6 libxext6 libxrender1 libjpeg-dev zlib1g-dev
  git curl wget unzip
)
missing_packages=()
for package in "${system_packages[@]}"; do
  if ! dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null | grep -qx installed; then
    missing_packages+=("$package")
  fi
done
if ((${#missing_packages[@]})); then
  if [[ $EUID -eq 0 ]]; then
    apt-get update
    apt-get install -y "${missing_packages[@]}"
  else
    sudo apt-get update
    sudo apt-get install -y "${missing_packages[@]}"
  fi
fi

export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  python3 -m pip install --user --upgrade uv
fi
uv sync --frozen --python 3.10 --extra cu128
uv pip install --python .venv/bin/python -r studio/requirements.txt
uv tool install huggingface_hub

echo "[OK] Fish Speech is ready. Run 'bash ./scripts/download_model.sh' if model weights are missing."
