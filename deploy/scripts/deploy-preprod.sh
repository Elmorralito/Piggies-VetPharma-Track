#!/usr/bin/env bash
# Deploy / activate the private pre-prod instance from a developer or agent machine.
#
# LOCAL ONLY. Pre-prod exists for rapid development and near-prod (UAT) testing, so it is
# deliberately NOT deployed by CI, the Papita hub, or any workflow. This script refuses to run
# when a CI environment is detected, and it can only ever target the pre-prod namespace.
#
# It uses YOUR kubeconfig (PVE-issued credentials or the Tailscale API-server proxy). No
# kubeconfig, token or secret is stored in this repo.
#
# Usage:
#   ./deploy/scripts/deploy-preprod.sh preflight
#   ./deploy/scripts/deploy-preprod.sh up --dry-run [--image-tag 1.9.0]
#   ./deploy/scripts/deploy-preprod.sh up --yes [--image-tag 1.9.0] [--no-rbac]
#   ./deploy/scripts/deploy-preprod.sh status | verify [--isolation] | logs <component> [--follow]
#   ./deploy/scripts/deploy-preprod.sh pause | resume
#   ./deploy/scripts/deploy-preprod.sh down [--purge] --yes
#
# Env:
#   PREPROD_KUBE_CONTEXT  kubectl/helm context to use (default: current context)
#   GHCR_USER, GHCR_TOKEN only needed the first time, to create the ghcr-pull Secret
#                         (token needs read:packages). Never written to disk outside a 0700 temp dir.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"

# Fixed on purpose: no env override, so this script cannot be pointed at the prod release.
readonly CHART="deploy/helm/piggies-vetpharma"
readonly NAMESPACE="piggies-vetpharma-preprod"
readonly RELEASE="piggies-vetpharma-preprod"
readonly PROD_NAMESPACE="piggies-vetpharma"
readonly FULLNAME="piggies-vetpharma" # chart fullnameOverride: resources are named piggies-vetpharma-*
readonly SECRET_DB="piggies-vetpharma-postgres"
readonly SECRET_APP="piggies-vetpharma-app"
readonly SECRET_PULL="ghcr-pull"
readonly SELECTOR="app.kubernetes.io/instance=${RELEASE}"

KUBE_CONTEXT="${PREPROD_KUBE_CONTEXT:-}"
ASSUME_YES=0
DRY_RUN=0
NO_RBAC=0
ISOLATION=0
PURGE=0
FOLLOW=0
IMAGE_TAG=""
WORKDIR=""

log() {
  printf '%s %s\n' "$1" "$2"
}

die() {
  printf 'ERROR %s\n' "$1" >&2
  exit 1
}

cleanup() {
  if [[ -n "${WORKDIR}" ]]; then
    rm -rf "${WORKDIR:?}"
  fi
}
trap cleanup EXIT

usage() {
  sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
}

# ---------------------------------------------------------------- guards

refuse_ci() {
  local var value
  for var in CI GITHUB_ACTIONS GITLAB_CI CIRCLECI BUILDKITE JENKINS_URL TF_BUILD TEAMCITY_VERSION; do
    value="${!var:-}"
    if [[ -n "${value}" && "${value}" != "false" && "${value}" != "0" ]]; then
      die "CI environment detected (${var}). Pre-prod is deployed locally by a person or agent, never by CI."
    fi
  done
}

validate_context() {
  [[ -z "${KUBE_CONTEXT}" ]] && return 0
  [[ "${KUBE_CONTEXT}" =~ ^[A-Za-z0-9_.:@/-]+$ ]] || die "PREPROD_KUBE_CONTEXT contains unsupported characters"
}

assert_not_prod() {
  [[ "${NAMESPACE}" != "${PROD_NAMESPACE}" ]] || die "refusing to touch the prod namespace '${PROD_NAMESPACE}'"
}

kc() {
  if [[ -n "${KUBE_CONTEXT}" ]]; then
    kubectl --context "${KUBE_CONTEXT}" "$@"
  else
    kubectl "$@"
  fi
}

kn() {
  kc -n "${NAMESPACE}" "$@"
}

hm() {
  if [[ -n "${KUBE_CONTEXT}" ]]; then
    helm --kube-context "${KUBE_CONTEXT}" "$@"
  else
    helm "$@"
  fi
}

require_tools() {
  local tool
  for tool in "$@"; do
    command -v "${tool}" >/dev/null 2>&1 || die "${tool} is required on PATH"
  done
}

can_i() {
  [[ "$(kn auth can-i "$1" "$2" 2>/dev/null || true)" == "yes" ]]
}

print_target() {
  local server
  server="$(kc config view --minify -o jsonpath='{.clusters[0].cluster.server}' 2>/dev/null || true)"
  log "INFO" "context=${KUBE_CONTEXT:-$(kc config current-context 2>/dev/null || echo '?')} server=${server:-?}"
  log "INFO" "namespace=${NAMESPACE} release=${RELEASE}"
}

confirm() {
  [[ "${ASSUME_YES}" == 1 ]] && return 0
  [[ -t 0 ]] || die "non-interactive shell: review the target above, then re-run with --yes"
  local reply
  read -r -p "Proceed against this cluster? [yes/N] " reply
  [[ "${reply}" == "yes" ]] || die "aborted"
}

# ---------------------------------------------------------------- preflight

cmd_preflight() {
  require_tools kubectl helm
  assert_not_prod
  kc get --raw /version --request-timeout=10s >/dev/null 2>&1 ||
    die "cannot reach the cluster. Join the tailnet (tailscale up) or the PVE VPN, then check 'kubectl config current-context'."
  print_target

  local ns_exists=0 missing=0 check verb resource
  kc get namespace "${NAMESPACE}" >/dev/null 2>&1 && ns_exists=1
  if ((ns_exists)); then
    log "OK" "namespace ${NAMESPACE} exists"
  elif [[ "$(kc auth can-i create namespaces 2>/dev/null || true)" == "yes" ]]; then
    log "OK" "namespace ${NAMESPACE} will be created"
  else
    die "namespace ${NAMESPACE} is missing and you cannot create it; ask a cluster admin to create it"
  fi

  for check in "create deployments.apps" "create statefulsets.apps" "create services" "create secrets" \
    "create jobs.batch" "create networkpolicies.networking.k8s.io" "create ingresses.networking.k8s.io"; do
    verb="${check%% *}"
    resource="${check#* }"
    if can_i "${verb}" "${resource}"; then
      log "OK" "can ${verb} ${resource}"
    else
      log "FAIL" "cannot ${verb} ${resource} in ${NAMESPACE}"
      missing=1
    fi
  done
  if can_i create roles.rbac.authorization.k8s.io; then
    log "OK" "can create roles (RBAC for live access will be installed)"
  else
    log "WARN" "cannot create roles: 'up' needs --no-rbac, or an admin must grant namespace admin"
  fi
  ((missing == 0)) || die "missing permissions in ${NAMESPACE}"
  log "INFO" "preflight passed"
}

# ---------------------------------------------------------------- secrets

ensure_namespace() {
  kc get namespace "${NAMESPACE}" >/dev/null 2>&1 && return 0
  log "INFO" "creating namespace ${NAMESPACE} (Pod Security: enforce baseline, warn restricted)"
  kc apply -f - <<EOF
apiVersion: v1
kind: Namespace
metadata:
  name: ${NAMESPACE}
  labels:
    pod-security.kubernetes.io/enforce: baseline
    pod-security.kubernetes.io/warn: restricted
    app.kubernetes.io/part-of: piggies-vetpharma
    piggies.io/environment: preprod
EOF
}

secret_exists() {
  kn get secret "$1" >/dev/null 2>&1
}

# Secrets are created once from random values and never printed or rotated here.
ensure_secrets() {
  require_tools openssl base64
  umask 077
  WORKDIR="$(mktemp -d)"

  if secret_exists "${SECRET_DB}"; then
    log "OK" "secret ${SECRET_DB} exists (left untouched)"
  else
    # A surviving data volume holds the OLD password; a fresh random one would lock the app out.
    if kn get pvc "data-${FULLNAME}-postgres-0" >/dev/null 2>&1; then
      die "PVC data-${FULLNAME}-postgres-0 exists but Secret ${SECRET_DB} is missing. Restore the Secret, or run 'down --purge --yes' to wipe the data and start clean."
    fi
    printf '%s' "piggies" >"${WORKDIR}/POSTGRES_USER"
    printf '%s' "piggies" >"${WORKDIR}/POSTGRES_DB"
    openssl rand -hex 24 | tr -d '\n' >"${WORKDIR}/POSTGRES_PASSWORD"
    kn create secret generic "${SECRET_DB}" \
      --from-file=POSTGRES_USER="${WORKDIR}/POSTGRES_USER" \
      --from-file=POSTGRES_DB="${WORKDIR}/POSTGRES_DB" \
      --from-file=POSTGRES_PASSWORD="${WORKDIR}/POSTGRES_PASSWORD" >/dev/null
    log "OK" "created secret ${SECRET_DB} (random password, not displayed)"
  fi

  if secret_exists "${SECRET_APP}"; then
    log "OK" "secret ${SECRET_APP} exists (left untouched)"
  else
    openssl rand -base64 48 | tr -d '\n' >"${WORKDIR}/JWT_SECRET_KEY"
    printf '%s' "piggies-vetpharma-track" >"${WORKDIR}/JWT_ISSUER"
    kn create secret generic "${SECRET_APP}" \
      --from-file=JWT_SECRET_KEY="${WORKDIR}/JWT_SECRET_KEY" \
      --from-file=JWT_ISSUER="${WORKDIR}/JWT_ISSUER" >/dev/null
    log "OK" "created secret ${SECRET_APP} (random JWT key, not displayed)"
  fi

  if secret_exists "${SECRET_PULL}"; then
    log "OK" "secret ${SECRET_PULL} exists (left untouched)"
    return 0
  fi
  local user="${GHCR_USER:-}" token="${GHCR_TOKEN:-}" auth
  [[ -n "${user}" && -n "${token}" ]] ||
    die "secret ${SECRET_PULL} is missing. Export GHCR_USER and GHCR_TOKEN (read:packages) once, e.g. GHCR_TOKEN=\"\$(gh auth token)\"."
  [[ "${user}" =~ ^[A-Za-z0-9-]+$ ]] || die "GHCR_USER has unexpected characters"
  [[ "${token}" =~ ^[A-Za-z0-9_]+$ ]] || die "GHCR_TOKEN has unexpected characters"
  auth="$(printf '%s:%s' "${user}" "${token}" | base64 | tr -d '\n')"
  printf '{"auths":{"ghcr.io":{"username":"%s","password":"%s","auth":"%s"}}}' \
    "${user}" "${token}" "${auth}" >"${WORKDIR}/.dockerconfigjson"
  kn create secret generic "${SECRET_PULL}" --type=kubernetes.io/dockerconfigjson \
    --from-file=.dockerconfigjson="${WORKDIR}/.dockerconfigjson" >/dev/null
  log "OK" "created secret ${SECRET_PULL} (token not displayed)"
}

# ---------------------------------------------------------------- deploy

resolve_image_tag() {
  local tag="${IMAGE_TAG}"
  if [[ -z "${tag}" ]]; then
    tag="$(awk -F'"' '/^appVersion:/ {print $2}' "${CHART}/Chart.yaml")"
  fi
  tag="${tag#v}"
  [[ "${tag}" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || die "invalid image tag '${tag}'"
  printf '%s' "${tag}"
}

cmd_up() {
  require_tools kubectl helm
  assert_not_prod
  local tag
  tag="$(resolve_image_tag)"

  local release_args=(
    --namespace "${NAMESPACE}"
    -f "${CHART}/values.yaml"
    -f "${CHART}/values.preprod.yaml" # never values.lab.yaml / values.public.yaml (prod Cognito + origin)
    --set "backend.image.tag=${tag}"
    --set "frontend.image.tag=${tag}"
  )
  if ((NO_RBAC)); then
    release_args+=(--set "access.rbac.enabled=false")
  fi

  log "INFO" "image_tag=${tag} rbac=$((NO_RBAC ? 0 : 1))"
  hm lint --strict "${CHART}" "${release_args[@]}" >/dev/null
  log "OK" "helm lint --strict"

  if ((DRY_RUN)); then
    log "INFO" "dry-run: resources that would be applied (nothing contacted, nothing created)"
    hm template "${RELEASE}" "${CHART}" "${release_args[@]}" | awk '/^kind:/ {print $2}' | sort | uniq -c
    return 0
  fi

  cmd_preflight
  if ((NO_RBAC == 0)) && ! can_i create roles.rbac.authorization.k8s.io; then
    die "you cannot create Roles here. Re-run with --no-rbac, or ask an admin for namespace admin."
  fi
  confirm
  ensure_namespace
  ensure_secrets

  log "INFO" "helm upgrade --install (atomic, waits for hooks incl. alembic migrate)"
  hm upgrade --install "${RELEASE}" "${CHART}" "${release_args[@]}" \
    --atomic --wait --timeout 10m --history-max 5
  cmd_verify
  log "INFO" "pre-prod is up. Access it over the tailnet/PVE LAN only; see docs/preprod-environment.md"
}

# ---------------------------------------------------------------- verify / status

probe_tcp() {
  kn exec "deploy/${FULLNAME}-backend" -- python -c 'import socket, sys
s = socket.socket()
s.settimeout(3)
try:
    s.connect((sys.argv[1], int(sys.argv[2])))
    print("open")
except Exception:
    print("closed")' "$1" "$2" 2>/dev/null || echo "error"
}

expect_probe() {
  local label="$1" host="$2" port="$3" want="$4" got
  got="$(probe_tcp "${host}" "${port}")"
  if [[ "${got}" == "${want}" ]]; then
    log "PASS" "${label}: ${got}"
    return 0
  fi
  log "FAIL" "${label}: got '${got}', expected '${want}'"
  return 1
}

cmd_verify() {
  require_tools kubectl helm
  assert_not_prod
  local failed=0 res status
  hm status "${RELEASE}" -n "${NAMESPACE}" >/dev/null 2>&1 || die "release ${RELEASE} not found in ${NAMESPACE}"

  while IFS= read -r res; do
    if kn rollout status "${res}" --timeout=180s </dev/null >/dev/null 2>&1; then
      log "PASS" "rollout ${res}"
    else
      log "FAIL" "rollout ${res}"
      failed=1
    fi
  done < <(kn get deploy,statefulset -l "${SELECTOR}" -o name)

  status="$(kn exec "deploy/${FULLNAME}-backend" -- python -c \
    "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/health/ready', timeout=5).status)" 2>/dev/null || echo "error")"
  if [[ "${status}" == "200" ]]; then
    log "PASS" "backend /health/ready (postgres + redis reachable)"
  else
    log "FAIL" "backend /health/ready: ${status}"
    failed=1
  fi

  if ((ISOLATION)); then
    # Allowed flows must work; a LAN host (misc-core) and the API server must be unreachable.
    expect_probe "backend -> postgres (allowed)" "${FULLNAME}-postgres" 5432 open || failed=1
    expect_probe "backend -> redis (allowed)" "${FULLNAME}-redis" 6379 open || failed=1
    expect_probe "backend -> misc-core 172.16.20.10:5432 (must be blocked)" "172.16.20.10" 5432 closed || failed=1
    expect_probe "backend -> kube-apiserver (must be blocked)" "kubernetes.default.svc" 443 closed || failed=1
    log "INFO" "a 'got open' on a must-be-blocked probe means NetworkPolicy is not enforced: check the CNI"
  fi

  ((failed == 0)) || die "verification failed"
  log "INFO" "verification passed"
}

cmd_status() {
  require_tools kubectl helm
  assert_not_prod
  print_target
  hm status "${RELEASE}" -n "${NAMESPACE}" 2>&1 | sed -n '1,8p' || true
  kn get pods,statefulset,pvc,ingress,networkpolicy -l "${SELECTOR}" -o wide
}

cmd_logs() {
  require_tools kubectl
  assert_not_prod
  local component="${1:-}"
  case "${component}" in
    backend | frontend | redis | postgres | migrate | worker-outbox | worker-projector | worker-scans | worker-receipt-extract) ;;
    *) die "component must be one of: backend frontend redis postgres migrate worker-outbox worker-projector worker-scans worker-receipt-extract" ;;
  esac
  if ((FOLLOW)); then
    kn logs -l "app.kubernetes.io/component=${component},${SELECTOR}" --all-containers --tail=200 --follow
  else
    kn logs -l "app.kubernetes.io/component=${component},${SELECTOR}" --all-containers --tail=200
  fi
}

# ---------------------------------------------------------------- pause / resume / down

cmd_pause() {
  require_tools kubectl
  assert_not_prod
  print_target
  confirm
  kn scale deployment -l "${SELECTOR}" --replicas=0
  kn scale statefulset -l "${SELECTOR}" --replicas=0
  log "INFO" "paused: pods stopped, PVC + Secrets kept. 'resume' (or 'up') brings it back."
}

cmd_resume() {
  require_tools kubectl
  assert_not_prod
  print_target
  confirm
  kn scale statefulset -l "${SELECTOR}" --replicas=1
  kn rollout status "statefulset/${FULLNAME}-postgres" --timeout=180s
  # Pre-prod runs every component at 1 replica (values.preprod.yaml).
  kn scale deployment -l "${SELECTOR}" --replicas=1
  cmd_verify
}

cmd_down() {
  require_tools kubectl helm
  assert_not_prod
  print_target
  if ((PURGE)); then
    log "WARN" "--purge DELETES the pre-prod database volume and its Secrets"
  fi
  confirm
  hm uninstall "${RELEASE}" -n "${NAMESPACE}" --wait || log "WARN" "release was not installed"
  if ((PURGE)); then
    kn delete pvc -l "${SELECTOR}" --ignore-not-found
    kn delete secret "${SECRET_DB}" "${SECRET_APP}" --ignore-not-found
    log "INFO" "purged. (${SECRET_PULL} kept so the next 'up' needs no GHCR token.)"
  else
    log "INFO" "uninstalled. Data volume and Secrets kept; 'up' restores the same database."
  fi
}

# ---------------------------------------------------------------- main

main() {
  local cmd="${1:-help}"
  [[ $# -gt 0 ]] && shift
  local positional=()

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --yes | -y) ASSUME_YES=1 ;;
      --dry-run) DRY_RUN=1 ;;
      --no-rbac) NO_RBAC=1 ;;
      --isolation) ISOLATION=1 ;;
      --purge) PURGE=1 ;;
      --follow | -f) FOLLOW=1 ;;
      --image-tag)
        [[ $# -ge 2 ]] || die "--image-tag requires a value"
        IMAGE_TAG="$2"
        shift
        ;;
      -h | --help) cmd="help" ;;
      -*) usage >&2; die "unknown flag: $1" ;;
      *) positional+=("$1") ;;
    esac
    shift
  done

  case "${cmd}" in
    help | -h | --help | "")
      usage
      exit 0
      ;;
  esac

  refuse_ci
  validate_context

  case "${cmd}" in
    preflight) cmd_preflight ;;
    up) cmd_up ;;
    status) cmd_status ;;
    verify) cmd_verify ;;
    logs) cmd_logs "${positional[@]+"${positional[@]}"}" ;;
    pause) cmd_pause ;;
    resume) cmd_resume ;;
    down) cmd_down ;;
    *)
      usage >&2
      die "unknown command: ${cmd}"
      ;;
  esac
}

main "$@"
