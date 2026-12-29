#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -x .venv/bin/python ]; then
  echo "[ERROR] .venv no encontrada. Ejecuta primero la instalación del entorno."
  exit 1
fi

if [ $# -lt 1 ] || [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  cat <<'USAGE'
Uso:
  ./scripts/run_long_story_auto.sh --story-file /ruta/cuento.txt --reference-id voz_id [opciones...]

Ejemplo (tu caso):
  ./scripts/run_long_story_auto.sh \
    --story-file "$HOME/Documentos/cuento.txt" \
    --reference-id entrenamiento \
    --training-dir "$HOME/Documentos/entrenamiento" \
    --output-file "$HOME/Documentos/cuento_final.wav"
USAGE
  [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ] && exit 0
  exit 1
fi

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
  echo "[INFO] API no está corriendo. Iniciando API local..."
  ./scripts/run_api_safe.sh >/tmp/fish_api_long_story.log 2>&1 &
  API_PID="$!"
  STARTED_API=1

  # Espera hasta 6 minutos para carga de modelo + warmup
  for _ in $(seq 1 180); do
    if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
      echo "[INFO] API lista."
      break
    fi
    sleep 2
  done
fi

if ! curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
  echo "[ERROR] API no quedó lista. Revisa log: /tmp/fish_api_long_story.log"
  exit 1
fi

exec .venv/bin/python scripts/generate_long_story.py "$@"
