#!/usr/bin/env bash
# Post-upgrade smoke for hub reusable-helm (and manual runs with kubectl access).
#
# Usage:
#   ./deploy/scripts/post-helm-smoke.sh
#   ./deploy/scripts/post-helm-smoke.sh --namespace piggies-vetpharma --ingress-host piggies.agroinversionesrbsas.com
#
# Checks (fail fast):
#   - Backend /health/live in-cluster (manifest gates.smoke_path)
#   - OpenAPI exposes receipt destination + tenant receipt_status_row_tones (#203)
#   - Optional ingress VIP probe (nginx LoadBalancer, Host header)
#   - Optional public origin (CloudFront/Envoy: 2xx/3xx, not 5xx)
set -euo pipefail

NS="${NAMESPACE:-piggies-vetpharma}"
RELEASE="${RELEASE:-piggies-vetpharma}"
HEALTH_PATH="${HEALTH_PATH:-/health/live}"
INGRESS_HOST="${INGRESS_HOST:-}"
PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-}"
INGRESS_LB_IP="${INGRESS_LB_IP:-172.16.30.50}"

log() { printf '%s %s\n' "$1" "$2"; }
die() { log "ERROR" "$1"; exit 1; }

usage() {
  cat <<'EOF'
Post-upgrade smoke (kubectl required).

Usage:
  ./deploy/scripts/post-helm-smoke.sh [options]

Options:
  --namespace NS
  --release NAME          Helm release prefix (default piggies-vetpharma)
  --health-path PATH      Backend liveness path (default /health/live)
  --ingress-host HOST     Host header for in-cluster ingress LB probe
  --public-origin URL     Public edge URL (e.g. https://piggies.agroinversionesrbsas.com)
  --ingress-lb-ip IP      nginx LoadBalancer IP (default 172.16.30.50)
  -h, --help
EOF
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --namespace) NS="$2"; shift 2 ;;
      --release) RELEASE="$2"; shift 2 ;;
      --health-path) HEALTH_PATH="$2"; shift 2 ;;
      --ingress-host) INGRESS_HOST="$2"; shift 2 ;;
      --public-origin) PUBLIC_ORIGIN="$2"; shift 2 ;;
      --ingress-lb-ip) INGRESS_LB_IP="$2"; shift 2 ;;
      -h | --help) usage; exit 0 ;;
      *) die "unknown argument: $1" ;;
    esac
  done
}

command -v kubectl >/dev/null 2>&1 || die "kubectl not found"

backend_deploy="${RELEASE}-backend"

backend_live() {
  local path="$1"
  log "INFO" "backend live probe ${path}"
  kubectl -n "${NS}" exec "deploy/${backend_deploy}" -c backend -- \
    python -c "
import urllib.request
r = urllib.request.urlopen('http://127.0.0.1:8000${path}', timeout=15)
body = r.read(64).decode('utf-8', 'replace')
assert r.status == 200, r.status
print(body[:200])
"
}

openapi_contract() {
  log "INFO" "openapi contract (#203 routes)"
  kubectl -n "${NS}" exec "deploy/${backend_deploy}" -c backend -- \
    python -c "
import json, urllib.request
doc = json.load(urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=30))
paths = doc.get('paths') or {}
need = [
    '/api/v1/procurement/receipt-imports/{receipt_import_id}/destination',
]
for p in need:
    assert p in paths, f'missing path {p}'
assert 'change_receipt_destination_api_v1_procurement_receipt_imports__receipt_import_id__destination_post' in json.dumps(paths)
schemas = (doc.get('components') or {}).get('schemas') or {}
found_tones = any('receipt_status_row_tones' in json.dumps(s) for s in schemas.values())
assert found_tones, 'receipt_status_row_tones missing from OpenAPI schemas'
print('openapi ok')
"
}

ingress_smoke() {
  local host="$1"
  local ip="$2"
  log "INFO" "ingress LB ${ip} Host=${host}"
  local ready
  ready="$(kubectl -n ingress-nginx get endpoints ingress-nginx-controller \
    -o jsonpath='{range .subsets[*].addresses[*]}{.ip}{" "}{end}' 2>/dev/null | wc -w)"
  ready="${ready// /}"
  [[ -n "${ready}" && "${ready}" -ge 1 ]] ||
    die "ingress-nginx-controller has no ready endpoints (VIP ${ip} may return 503)"
  local code
  # Probe through the in-cluster controller (LAN VIP is HTTP-only; TLS is upstream).
  code="$(kubectl -n ingress-nginx exec deploy/ingress-nginx-controller -- \
    curl -sS -o /dev/null -w '%{http_code}' \
    --connect-timeout 5 --max-time 15 \
    -H "Host: ${host}" \
    "http://127.0.0.1/" 2>/dev/null || true)"
  if [[ "${code}" =~ ^[45] ]]; then
    die "ingress LB returned HTTP ${code} (check ingress-nginx endpoints on ${ip})"
  fi
  log "INFO" "ingress LB HTTP ${code} (2xx/3xx expected behind OIDC edge)"
}

public_edge_smoke() {
  local origin="${1%/}"
  log "INFO" "public edge ${origin}"
  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' \
    --connect-timeout 8 --max-time 20 \
    "${origin}${HEALTH_PATH}" || true)"
  case "${code}" in
    2*) log "INFO" "public ${HEALTH_PATH} -> ${code}" ;;
    3*) log "INFO" "public ${HEALTH_PATH} -> ${code} (redirect at edge is OK)" ;;
    503)
      die "public ${HEALTH_PATH} -> 503 (CloudFront/origin path; check ingress-nginx on 172.16.30.50 and worker NotReady)"
      ;;
    000 | "")
      die "public ${HEALTH_PATH} unreachable (DNS/Tailscale/CloudFront)"
      ;;
    *)
      die "public ${HEALTH_PATH} -> unexpected HTTP ${code}"
      ;;
  esac
}

main() {
  parse_args "$@"
  kubectl -n "${NS}" get "deploy/${backend_deploy}" >/dev/null 2>&1 ||
    die "missing deploy/${backend_deploy} in ${NS}"

  backend_live "${HEALTH_PATH}"
  openapi_contract

  if [[ -n "${INGRESS_HOST}" ]]; then
    ingress_smoke "${INGRESS_HOST}" "${INGRESS_LB_IP}"
  fi
  if [[ -n "${PUBLIC_ORIGIN}" ]]; then
    public_edge_smoke "${PUBLIC_ORIGIN}"
  fi

  log "INFO" "post-helm smoke passed"
}

main "$@"
