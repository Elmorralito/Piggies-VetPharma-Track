#!/bin/sh
set -eu

role="${1:-api}"
shift || true

case "$role" in
  api)
    exec uvicorn piggies_vetpharma_track.presentation.api.app:create_app \
      --factory \
      --host 0.0.0.0 \
      --port "${PORT:-8000}" \
      "$@"
    ;;
  migrate)
    exec alembic upgrade head "$@"
    ;;
  outbox)
    exec python -m piggies_vetpharma_track.infrastructure.workers outbox "$@"
    ;;
  projector)
    exec python -m piggies_vetpharma_track.infrastructure.workers projector "$@"
    ;;
  scans)
    exec python -m piggies_vetpharma_track.infrastructure.workers scans "$@"
    ;;
  receipt-extract)
    exec python -m piggies_vetpharma_track.infrastructure.workers receipt-extract "$@"
    ;;
  orchestrator-heavy)
    exec python -m piggies_vetpharma_track.infrastructure.workers orchestrator-heavy "$@"
    ;;
  orchestrator-realtime)
    exec python -m piggies_vetpharma_track.infrastructure.workers orchestrator-realtime "$@"
    ;;
  *)
    exec "$role" "$@"
    ;;
esac
