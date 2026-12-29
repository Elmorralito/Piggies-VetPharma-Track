#!/usr/bin/env bash
# Deploy / activate the private pre-prod instance from a developer or agent machine.
#
# Agent contract: .agents/skills/preprod-deploy/SKILL.md
# Skill entrypoint (preferred for agents):
#   .agents/skills/preprod-deploy/scripts/deploy-preprod.sh
# This file is the implementation; the skill wrapper execs it.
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
#   ./deploy/scripts/deploy-preprod.sh nodes          # Ready/NotReady summary (no Proxmox needed)
#   ./deploy/scripts/deploy-preprod.sh build-push [--image-tag preprod-<sha>]
#   ./deploy/scripts/deploy-preprod.sh up --dry-run [--image-tag 1.10.0]
#   ./deploy/scripts/deploy-preprod.sh up --yes [--image-tag 1.10.0] [--no-rbac]
#   ./deploy/scripts/deploy-preprod.sh up --yes --from-local   # build+push HEAD, then helm up (Always)
#   ./deploy/scripts/deploy-preprod.sh status | verify [--isolation] | logs <component> [--follow]
#   ./deploy/scripts/deploy-preprod.sh pause | resume
#   ./deploy/scripts/deploy-preprod.sh down [--purge] --yes
#
# Env:
#   PREPROD_KUBECONFIG    kubeconfig file (exported as KUBECONFIG for kubectl/helm)
#   PREPROD_KUBE_CONTEXT  kubectl/helm context (default: current context in that kubeconfig)
#   GHCR_USER, GHCR_TOKEN create/refresh ghcr-pull (read:packages); build-push also needs write:packages
#   GHCR_OWNER            GHCR namespace (default: elmorralito). Images:
#                         ghcr.io/$GHCR_OWNER/piggies-vetpharma-track-{backend,frontend}
#   GOOGLE_OAUTH_* / GITHUB_OAUTH_*  optional direct socials (no Cognito). Each provider needs
#                         CLIENT_ID + CLIENT_SECRET + REDIRECT_URIS together; patched onto the app Secret.
#   PREPROD_TS_AUTHKEY    reusable Tailscale auth key for deploy/preprod/tailscale-https-gw.yaml
#                         (MagicDNS https://piggies-preprod.<tailnet>.ts.net). Creates Secret
#                         piggies-preprod-ts-auth in namespace tailscale when missing.
#   Never written to disk outside a 0700 temp dir; never printed.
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
readonly SECRET_OAUTH_STATE="piggies-oauth-state"
readonly SECRET_PULL="ghcr-pull"
readonly TS_NAMESPACE="tailscale"
readonly SECRET_TS_AUTH="piggies-preprod-ts-auth"
readonly TS_GW_MANIFEST="${ROOT}/deploy/preprod/tailscale-https-gw.yaml"
readonly TS_GW_DEPLOY="piggies-preprod-ts"
readonly SELECTOR="app.kubernetes.io/instance=${RELEASE}"
readonly GHCR_OWNER="${GHCR_OWNER:-elmorralito}"
readonly BACKEND_IMAGE="ghcr.io/${GHCR_OWNER}/piggies-vetpharma-track-backend"
readonly FRONTEND_IMAGE="ghcr.io/${GHCR_OWNER}/piggies-vetpharma-track-frontend"

# Prefer an explicit admin/operator kubeconfig when set (does not rewrite the user's default).
if [[ -n "${PREPROD_KUBECONFIG:-}" ]]; then
  export KUBECONFIG="${PREPROD_KUBECONFIG}"
fi

KUBE_CONTEXT="${PREPROD_KUBE_CONTEXT:-}"
ASSUME_YES=0
DRY_RUN=0
NO_RBAC=0
ISOLATION=0
PURGE=0
FOLLOW=0
FROM_LOCAL=0
IMAGE_TAG=""
PULL_POLICY=""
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
  local server ctx
  server="$(kc config view --minify -o jsonpath='{.clusters[0].cluster.server}' 2>/dev/null || true)"
  ctx="${KUBE_CONTEXT:-$(kc config current-context 2>/dev/null || echo '?')}"
  log "INFO" "context=${ctx} server=${server:-?}"
  log "INFO" "namespace=${NAMESPACE} release=${RELEASE}"
  if [[ "${ctx}" == *piggies-deploy* || "${ctx}" == *github-deploy* ]]; then
    log "WARN" "context '${ctx}' is often prod-scoped and cannot manage preprod; export PREPROD_KUBECONFIG=\$HOME/.kube/k8s-ha-admin.conf"
  fi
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

# Merge selected stringData keys into an existing Secret without rewriting other keys.
# Args: secret_name key=value ...  (values never printed)
patch_secret_stringdata() {
  local name="$1" key value payload="{" pair first=1
  shift
  (( $# > 0 )) || return 0
  payload='{"stringData":{'
  for pair in "$@"; do
    key="${pair%%=*}"
    value="${pair#*=}"
    ((first)) || payload+=','
    first=0
    # JSON-escape via python (no echo of value to the terminal).
    payload+="$(KEY="$key" VAL="$value" python3 -c 'import json,os; print(json.dumps(os.environ["KEY"])+":"+json.dumps(os.environ["VAL"]))')"
  done
  payload+='}}'
  kn patch secret "${name}" --type merge -p "${payload}" >/dev/null
}

# Optional direct Google/GitHub (no Cognito). All three keys of a provider or none.
# Export GOOGLE_OAUTH_* / GITHUB_OAUTH_* before `up`; redirect URI host must match
# frontend.publicOrigin (http://piggies-preprod.lab.papita/api/auth/oauth/<provider>/callback).
apply_direct_oauth_from_env() {
  local -a pairs=()
  local g_id="${GOOGLE_OAUTH_CLIENT_ID:-}" g_sec="${GOOGLE_OAUTH_CLIENT_SECRET:-}" g_uri="${GOOGLE_OAUTH_REDIRECT_URIS:-}"
  local h_id="${GITHUB_OAUTH_CLIENT_ID:-}" h_sec="${GITHUB_OAUTH_CLIENT_SECRET:-}" h_uri="${GITHUB_OAUTH_REDIRECT_URIS:-}"
  local g_n=0 h_n=0

  [[ -n "${g_id}" ]] && g_n=$((g_n + 1))
  [[ -n "${g_sec}" ]] && g_n=$((g_n + 1))
  [[ -n "${g_uri}" ]] && g_n=$((g_n + 1))
  [[ -n "${h_id}" ]] && h_n=$((h_n + 1))
  [[ -n "${h_sec}" ]] && h_n=$((h_n + 1))
  [[ -n "${h_uri}" ]] && h_n=$((h_n + 1))

  if ((g_n != 0 && g_n != 3)); then
    die "Google OAuth needs GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, and GOOGLE_OAUTH_REDIRECT_URIS together (or leave all unset)."
  fi
  if ((h_n != 0 && h_n != 3)); then
    die "GitHub OAuth needs GITHUB_OAUTH_CLIENT_ID, GITHUB_OAUTH_CLIENT_SECRET, and GITHUB_OAUTH_REDIRECT_URIS together (or leave all unset)."
  fi
  if ((g_n == 0 && h_n == 0)); then
    log "INFO" "no GOOGLE_OAUTH_* / GITHUB_OAUTH_* in env; direct social buttons stay off until those are patched onto ${SECRET_APP}"
    return 0
  fi
  ((g_n == 3)) && pairs+=(
    "GOOGLE_OAUTH_CLIENT_ID=${g_id}"
    "GOOGLE_OAUTH_CLIENT_SECRET=${g_sec}"
    "GOOGLE_OAUTH_REDIRECT_URIS=${g_uri}"
  )
  ((h_n == 3)) && pairs+=(
    "GITHUB_OAUTH_CLIENT_ID=${h_id}"
    "GITHUB_OAUTH_CLIENT_SECRET=${h_sec}"
    "GITHUB_OAUTH_REDIRECT_URIS=${h_uri}"
  )
  # Keep Cognito off: never set PUBLIC_DIRECT_AUTH=false from this path.
  pairs+=("PUBLIC_DIRECT_AUTH=true")
  patch_secret_stringdata "${SECRET_APP}" "${pairs[@]}"
  log "OK" "patched ${SECRET_APP} with direct OAuth provider keys (values not displayed)"
}

# Secrets are created once from random values and never printed or rotated here.
ensure_secrets() {
  require_tools openssl base64 python3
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
  apply_direct_oauth_from_env

  if secret_exists "${SECRET_OAUTH_STATE}"; then
    log "OK" "secret ${SECRET_OAUTH_STATE} exists (left untouched)"
  else
    openssl rand -base64 48 | tr -d '\n' >"${WORKDIR}/OAUTH_STATE_SECRET"
    kn create secret generic "${SECRET_OAUTH_STATE}" \
      --from-file=OAUTH_STATE_SECRET="${WORKDIR}/OAUTH_STATE_SECRET" >/dev/null
    log "OK" "created secret ${SECRET_OAUTH_STATE} (random PKCE key, not displayed)"
  fi

  if secret_exists "${SECRET_PULL}"; then
    log "OK" "secret ${SECRET_PULL} exists (left untouched)"
    return 0
  fi
  local user="${GHCR_USER:-}" token="${GHCR_TOKEN:-}" auth
  [[ -n "${user}" && -n "${token}" ]] ||
    die "secret ${SECRET_PULL} is missing. Export GHCR_USER and GHCR_TOKEN (read:packages) once, e.g. GHCR_TOKEN=\"\$(gh auth token)\"."
  [[ "${user}" =~ ^[A-Za-z0-9-]+$ ]] || die "GHCR_USER has unexpected characters"
  [[ "${token}" =~ ^[A-Za-z0-9_./+=-]+$ ]] || die "GHCR_TOKEN has unexpected characters"
  auth="$(printf '%s:%s' "${user}" "${token}" | base64 | tr -d '\n')"
  printf '{"auths":{"ghcr.io":{"username":"%s","password":"%s","auth":"%s"}}}' \
    "${user}" "${token}" "${auth}" >"${WORKDIR}/.dockerconfigjson"
  kn create secret generic "${SECRET_PULL}" --type=kubernetes.io/dockerconfigjson \
    --from-file=.dockerconfigjson="${WORKDIR}/.dockerconfigjson" >/dev/null
  log "OK" "created secret ${SECRET_PULL} (token not displayed)"
}

# Tailscale HTTPS gateway (public TLD *.ts.net) so Google OAuth accepts the origin.
ensure_ts_https_gw() {
  require_tools kubectl
  [[ -f "${TS_GW_MANIFEST}" ]] || die "missing ${TS_GW_MANIFEST}"
  kc get namespace "${TS_NAMESPACE}" >/dev/null 2>&1 ||
    die "namespace ${TS_NAMESPACE} is missing (expected for k8s-public-gw / preprod HTTPS)."

  if kc -n "${TS_NAMESPACE}" get secret "${SECRET_TS_AUTH}" >/dev/null 2>&1; then
    log "OK" "secret ${TS_NAMESPACE}/${SECRET_TS_AUTH} exists (left untouched)"
  else
    local key="${PREPROD_TS_AUTHKEY:-}"
    [[ -n "${key}" ]] ||
      die "secret ${TS_NAMESPACE}/${SECRET_TS_AUTH} missing. Create a reusable Tailscale auth key (Devices → Auth keys), then: export PREPROD_TS_AUTHKEY=tskey-auth-… and re-run up."
    umask 077
    local tmp
    tmp="$(mktemp)"
    printf '%s' "${key}" >"${tmp}"
    kc -n "${TS_NAMESPACE}" create secret generic "${SECRET_TS_AUTH}" \
      --from-file=TS_AUTHKEY="${tmp}" >/dev/null
    rm -f "${tmp}"
    log "OK" "created secret ${TS_NAMESPACE}/${SECRET_TS_AUTH} (key not displayed)"
  fi

  log "INFO" "applying Tailscale HTTPS gateway ${TS_GW_DEPLOY}"
  kc apply -f "${TS_GW_MANIFEST}" >/dev/null
  kc -n "${TS_NAMESPACE}" rollout status "deploy/${TS_GW_DEPLOY}" --timeout=180s </dev/null >/dev/null
  log "OK" "Tailscale HTTPS gateway ready — use https://piggies-preprod.<tailnet>.ts.net (see frontend.publicOrigin)"
}

# ---------------------------------------------------------------- nodes / images / deploy

cmd_nodes() {
  require_tools kubectl
  assert_not_prod
  kc get --raw /version --request-timeout=10s >/dev/null 2>&1 ||
    die "cannot reach the cluster. Join the tailnet (tailscale up) or the PVE VPN; set PREPROD_KUBECONFIG if needed."
  print_target
  kc get nodes -o wide
  local ready not_ready
  ready="$(kc get nodes --no-headers 2>/dev/null | awk '$2 ~ /^Ready/ {c++} END {print c+0}')"
  not_ready="$(kc get nodes --no-headers 2>/dev/null | awk '$2 !~ /^Ready/ {c++} END {print c+0}')"
  log "INFO" "ready_nodes=${ready} not_ready_nodes=${not_ready}"
  if ((not_ready > 0)); then
    log "WARN" "some nodes are NotReady/SchedulingDisabled. Start worker VMs via the Proxmox UI, 'qm start', or (optional) proxmox-ve MCP — deploy itself does not need Proxmox."
  fi
}

default_local_tag() {
  local sha
  sha="$(git -C "${ROOT}" rev-parse --short=12 HEAD 2>/dev/null || true)"
  [[ -n "${sha}" ]] || die "cannot resolve git HEAD for a local image tag"
  printf 'preprod-%s' "${sha}"
}

resolve_image_tag() {
  local tag="${IMAGE_TAG}"
  if [[ -z "${tag}" ]]; then
    if ((FROM_LOCAL)); then
      tag="$(default_local_tag)"
    else
      tag="$(awk -F'"' '/^appVersion:/ {print $2}' "${CHART}/Chart.yaml")"
    fi
  fi
  tag="${tag#v}"
  [[ "${tag}" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || die "invalid image tag '${tag}'"
  printf '%s' "${tag}"
}

docker_login_ghcr() {
  local user="${GHCR_USER:-}" token="${GHCR_TOKEN:-}"
  if [[ -n "${user}" && -n "${token}" ]]; then
    [[ "${user}" =~ ^[A-Za-z0-9-]+$ ]] || die "GHCR_USER has unexpected characters"
    [[ "${token}" =~ ^[A-Za-z0-9_./+=-]+$ ]] || die "GHCR_TOKEN has unexpected characters"
    printf '%s' "${token}" | docker login ghcr.io -u "${user}" --password-stdin >/dev/null
    log "OK" "docker logged in to ghcr.io as ${user} (token not displayed)"
    return 0
  fi
  # Reuse an existing docker login to ghcr.io (do not print credentials).
  if docker system info >/dev/null 2>&1 &&
    python3 -c 'import json,os,sys
p=os.path.expanduser("~/.docker/config.json")
sys.exit(0 if os.path.exists(p) and "ghcr.io" in json.load(open(p)).get("auths",{}) else 1)'; then
    log "OK" "using existing docker credentials for ghcr.io (GHCR_USER/TOKEN unset)"
    return 0
  fi
  die "export GHCR_USER and GHCR_TOKEN (write:packages for push, read:packages for cluster pull), or docker login ghcr.io first."
}

cmd_build_push() {
  require_tools docker git
  assert_not_prod
  local tag
  # Standalone build-push defaults to a HEAD-based tag so unreleased commits are shippable.
  if [[ -z "${IMAGE_TAG}" ]]; then
    IMAGE_TAG="$(default_local_tag)"
  fi
  tag="$(resolve_image_tag)"
  IMAGE_TAG="${tag}"
  docker_login_ghcr

  # k8s-ha workers are amd64. Colima on Apple Silicon otherwise publishes an arm64 image the nodes cannot run.
  local platform="${PREPROD_IMAGE_PLATFORM:-linux/amd64}"
  log "INFO" "building ${BACKEND_IMAGE}:${tag} from modules/backend platform=${platform}"
  docker build --platform "${platform}" -t "${BACKEND_IMAGE}:${tag}" "${ROOT}/modules/backend"
  log "INFO" "building ${FRONTEND_IMAGE}:${tag} from modules/frontend platform=${platform}"
  docker build --platform "${platform}" -t "${FRONTEND_IMAGE}:${tag}" "${ROOT}/modules/frontend"
  log "INFO" "pushing ${BACKEND_IMAGE}:${tag}"
  docker push "${BACKEND_IMAGE}:${tag}"
  log "INFO" "pushing ${FRONTEND_IMAGE}:${tag}"
  docker push "${FRONTEND_IMAGE}:${tag}"
  log "OK" "images pushed tag=${tag} (use: up --yes --image-tag ${tag})"
}

cmd_up() {
  require_tools kubectl helm
  assert_not_prod
  local tag policy
  tag="$(resolve_image_tag)"
  IMAGE_TAG="${tag}"

  if ((FROM_LOCAL)); then
    ((DRY_RUN)) && die "--from-local cannot be combined with --dry-run (build would still push)"
    PULL_POLICY="${PULL_POLICY:-Always}"
  fi

  policy="${PULL_POLICY:-}"
  local release_args=(
    --namespace "${NAMESPACE}"
    -f "${CHART}/values.yaml"
    -f "${CHART}/values.preprod.yaml" # never values.lab.yaml / values.public.yaml (prod Cognito + origin)
    --set "backend.image.tag=${tag}"
    --set "frontend.image.tag=${tag}"
  )
  if [[ -n "${policy}" ]]; then
    release_args+=(--set "backend.image.pullPolicy=${policy}" --set "frontend.image.pullPolicy=${policy}")
  fi
  if ((NO_RBAC)); then
    release_args+=(--set "access.rbac.enabled=false")
  fi

  log "INFO" "image_tag=${tag} pull_policy=${policy:-chart-default} from_local=$((FROM_LOCAL)) rbac=$((NO_RBAC ? 0 : 1))"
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
  if ((FROM_LOCAL)); then
    cmd_build_push
    tag="$(resolve_image_tag)"
    IMAGE_TAG="${tag}"
    # refresh tag on release_args (build may have normalized IMAGE_TAG)
    release_args=(
      --namespace "${NAMESPACE}"
      -f "${CHART}/values.yaml"
      -f "${CHART}/values.preprod.yaml"
      --set "backend.image.tag=${tag}"
      --set "frontend.image.tag=${tag}"
      --set "backend.image.pullPolicy=${PULL_POLICY}"
      --set "frontend.image.pullPolicy=${PULL_POLICY}"
    )
    if ((NO_RBAC)); then
      release_args+=(--set "access.rbac.enabled=false")
    fi
  fi
  ensure_namespace
  ensure_secrets

  log "INFO" "helm upgrade --install (atomic, waits for hooks incl. alembic migrate)"
  hm upgrade --install "${RELEASE}" "${CHART}" "${release_args[@]}" \
    --atomic --wait --timeout 20m --history-max 5
  ensure_ts_https_gw
  cmd_verify
  log "INFO" "pre-prod is up. OAuth origin: frontend.publicOrigin (*.ts.net); LAN nginx host still works for password login. See docs/preprod-environment.md"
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
    local lan_probe_host="${ISOLATION_LAN_HOST:-192.0.2.10}"
    expect_probe "backend -> misc-core ${lan_probe_host}:5432 (must be blocked)" "${lan_probe_host}" 5432 closed || failed=1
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
    kn delete secret "${SECRET_DB}" "${SECRET_APP}" "${SECRET_OAUTH_STATE}" --ignore-not-found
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
      --from-local) FROM_LOCAL=1 ;;
      --pull-policy)
        [[ $# -ge 2 ]] || die "--pull-policy requires a value"
        PULL_POLICY="$2"
        [[ "${PULL_POLICY}" =~ ^(Always|IfNotPresent|Never)$ ]] || die "--pull-policy must be Always|IfNotPresent|Never"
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
    nodes) cmd_nodes ;;
    build-push) cmd_build_push ;;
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
