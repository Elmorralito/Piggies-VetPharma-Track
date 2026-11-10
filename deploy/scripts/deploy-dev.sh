#!/usr/bin/env bash
# Local / dev stack via Docker Compose (postgres, migrate, api, workers, frontend).
#
# Usage:
#   ./deploy/scripts/deploy-dev.sh              # up (default)
#   ./deploy/scripts/deploy-dev.sh up [--build] # start (rebuild images)
#   ./deploy/scripts/deploy-dev.sh down         # stop and remove containers
#   ./deploy/scripts/deploy-dev.sh restart      # recreate services
#   ./deploy/scripts/deploy-dev.sh status       # compose ps
#   ./deploy/scripts/deploy-dev.sh logs [svc]   # follow logs (optional service)
#   ./deploy/scripts/deploy-dev.sh wait         # wait until api + frontend are healthy
#
# Env:
#   COMPOSE_FILE   override compose file (default: compose.yaml at repo root)
#   WAIT_TIMEOUT_S health wait timeout in seconds (default: 180)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"

COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml}"
WAIT_TIMEOUT_S="${WAIT_TIMEOUT_S:-180}"
API_URL="${API_URL:-http://127.0.0.1:8000/health/live}"
FRONTEND_URL="${FRONTEND_URL:-http://127.0.0.1:3000}"

log() {
  printf '%s %s\n' "$1" "$2"
}

die() {
  log "ERROR" "$1"
  exit 1
}

require_compose() {
  if docker compose version >/dev/null 2>&1; then
    return 0
  fi
  die "docker compose is required (Docker Compose V2 plugin)"
}

compose() {
  docker compose -f "${COMPOSE_FILE}" "$@"
}

wait_http() {
  local name="$1"
  local url="$2"
  local deadline=$((SECONDS + WAIT_TIMEOUT_S))
  log "INFO" "Waiting for ${name} (${url})..."
  while ((SECONDS < deadline)); do
    if curl -fsS --max-time 3 "${url}" >/dev/null 2>&1; then
      log "INFO" "${name} is up"
      return 0
    fi
    sleep 2
  done
  die "${name} did not become ready within ${WAIT_TIMEOUT_S}s"
}

cmd_up() {
  local build_flag=()
  if [[ "${1:-}" == "--build" ]] || [[ "${1:-}" == "-b" ]]; then
    build_flag=(--build)
  fi
  log "INFO" "Starting local stack (${COMPOSE_FILE})..."
  if ((${#build_flag[@]} > 0)); then
    compose up -d "${build_flag[@]}"
  else
    compose up -d
  fi
  cmd_wait
  log "INFO" "API:      http://127.0.0.1:8000"
  log "INFO" "Frontend: http://127.0.0.1:3000"
  log "INFO" "Postgres: localhost:5432 (piggies/piggies/piggies)"
}

cmd_down() {
  log "INFO" "Stopping local stack..."
  compose down
}

cmd_restart() {
  log "INFO" "Restarting local stack..."
  compose up -d --force-recreate --build
  cmd_wait
}

cmd_status() {
  compose ps
}

cmd_logs() {
  if [[ $# -gt 0 ]]; then
    compose logs -f --tail=200 "$@"
  else
    compose logs -f --tail=200
  fi
}

cmd_wait() {
  wait_http "api" "${API_URL}"
  wait_http "frontend" "${FRONTEND_URL}"
}

usage() {
  cat <<'EOF'
Local / dev stack via Docker Compose (postgres, migrate, api, workers, frontend).

Usage:
  ./deploy/scripts/deploy-dev.sh              # up (default)
  ./deploy/scripts/deploy-dev.sh up [--build] # start (rebuild images)
  ./deploy/scripts/deploy-dev.sh down         # stop and remove containers
  ./deploy/scripts/deploy-dev.sh restart      # recreate services
  ./deploy/scripts/deploy-dev.sh status       # compose ps
  ./deploy/scripts/deploy-dev.sh logs [svc]   # follow logs (optional service)
  ./deploy/scripts/deploy-dev.sh wait         # wait until api + frontend are healthy

Env:
  COMPOSE_FILE   override compose file (default: compose.yaml at repo root)
  WAIT_TIMEOUT_S health wait timeout in seconds (default: 180)
EOF
}

main() {
  local cmd="${1:-up}"
  if [[ $# -gt 0 ]]; then
    shift
  fi

  case "${cmd}" in
    -h | --help | help)
      usage
      exit 0
      ;;
  esac

  require_compose
  [[ -f "${COMPOSE_FILE}" ]] || die "compose file not found: ${COMPOSE_FILE}"

  case "${cmd}" in
    up) cmd_up "$@" ;;
    down) cmd_down ;;
    restart) cmd_restart ;;
    status | ps) cmd_status ;;
    logs) cmd_logs "$@" ;;
    wait) cmd_wait ;;
    *)
      usage
      die "unknown command: ${cmd}"
      ;;
  esac
}

main "$@"
