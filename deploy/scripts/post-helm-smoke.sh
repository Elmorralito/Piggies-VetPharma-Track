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
#   - Optional ingress VIP probe from the app namespace (Host header → MetalLB VIP)
#   - Optional public origin (CloudFront/Envoy: 2xx/3xx, not 5xx)
#
# Ingress VIP is probed via kubectl exec into the backend deploy so the hub
# namespace-scoped github-deploy SA does not need get/exec on ingress-nginx.
set -euo pipefail

NS="${NAMESPACE:-piggies-vetpharma}"
RELEASE="${RELEASE:-piggies-vetpharma}"
HEALTH_PATH="${HEALTH_PATH:-/health/live}"
INGRESS_HOST="${INGRESS_HOST:-}"
PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-}"
INGRESS_LB_IP="${INGRESS_LB_IP:-192.0.2.50}"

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
  --ingress-lb-ip IP      nginx LoadBalancer IP (default 192.0.2.50; set INGRESS_LB_IP)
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
  # Probe MetalLB VIP from the app namespace (deploy SA has no ingress-nginx RBAC).
  # Do not follow redirects so 307 from oauth2/OIDC edge still counts as healthy.
  local code
  code="$(
    kubectl -n "${NS}" exec "deploy/${backend_deploy}" -c backend -- \
      env "SMOKE_INGRESS_IP=${ip}" "SMOKE_INGRESS_HOST=${host}" \
      python -c '
import os, urllib.error, urllib.request

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

ip = os.environ["SMOKE_INGRESS_IP"]
host = os.environ["SMOKE_INGRESS_HOST"]
opener = urllib.request.build_opener(_NoRedirect)
req = urllib.request.Request(f"http://{ip}/", headers={"Host": host})
try:
    with opener.open(req, timeout=15) as resp:
        print(resp.status)
except urllib.error.HTTPError as err:
    print(err.code)
except Exception as err:
    raise SystemExit(f"ingress VIP {ip} unreachable: {err}") from err
'
  )" || die "ingress VIP probe failed (exec into ${backend_deploy}; VIP ${ip} Host=${host})"
  code="${code//$'\r'/}"
  code="${code##*$'\n'}"
  if [[ -z "${code}" || ! "${code}" =~ ^[0-9]+$ ]]; then
    die "ingress LB returned non-numeric status ${code:-<empty>} (VIP ${ip})"
  fi
  if ((code >= 400)); then
    die "ingress LB returned HTTP ${code} (VIP ${ip} Host=${host}; check ingress-nginx / worker NotReady)"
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
      die "public ${HEALTH_PATH} -> 503 (CloudFront/origin path; check ingress-nginx on ${INGRESS_LB_IP} and worker NotReady)"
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
