#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -x .venv/bin/python ]; then
  echo "[ERROR] .venv not found. Run environment setup first."
  exit 1
fi

if [ $# -lt 1 ]; then
  cat <<'USAGE'
Usage:
  ./scripts/run_seed_gallery.sh "Your text here" [extra args...]

Examples:
  ./scripts/run_seed_gallery.sh "(serious) ...texto..." --seed-start 1 --seed-end 16
  ./scripts/run_seed_gallery.sh "Texto..." --seed-list 7,12,18,42
  ./scripts/run_seed_gallery.sh "Texto..." --reference-id narrator_dark
USAGE
  exit 1
fi

TEXT="$1"
shift

exec .venv/bin/python scripts/seed_gallery.py --text "$TEXT" "$@"
