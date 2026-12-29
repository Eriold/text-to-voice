#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ $# -lt 1 ] || [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  cat <<'USAGE'
Usage:
  ./scripts/run_seed_gallery_auto.sh "Your text here" [extra args...]

Example:
  ./scripts/run_seed_gallery_auto.sh "(serious) ...texto..." --seed-start 1 --seed-end 16
USAGE
  [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ] && exit 0
  exit 1
fi

TEXT="$1"
shift

HEALTH_URL="http://127.0.0.1:8080/v1/health"
STARTED_API=0
API_PID=""

cleanup() {
  if [ "$STARTED_API" -eq 1 ] && [ -n "$API_PID" ]; then
    kill "$API_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

if ! curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
  echo "[INFO] API not running. Starting local API..."
  ./scripts/run_api_safe.sh >/tmp/fish_api_seed_gallery.log 2>&1 &
  API_PID="$!"
  STARTED_API=1

  # Wait up to 6 minutes for model load + warmup
  for _ in $(seq 1 180); do
    if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
      echo "[INFO] API is ready."
      break
    fi
    sleep 2
  done
fi

if ! curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
  echo "[ERROR] API did not become ready. Check log: /tmp/fish_api_seed_gallery.log"
  exit 1
fi

./scripts/run_seed_gallery.sh "$TEXT" "$@"
