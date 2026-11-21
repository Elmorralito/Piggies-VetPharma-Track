#!/usr/bin/env bash
# Request a Helm deploy (or template dry-run) on the Papita hub.
#
# This repo never holds a cluster kubeconfig. Live `helm upgrade` runs on the hub
# after repository_dispatch (see .papita/helm.yaml + docs/multi-repo-helm-deploy.md).
# papita-helm-deploy.yml calls this script; you can also run it locally with gh auth.
#
# Usage:
#   ./deploy/scripts/deploy-helm.sh
#   ./deploy/scripts/deploy-helm.sh --image-tag latest
#   ./deploy/scripts/deploy-helm.sh --image-tag 1.12.0 --ref v1.12.0
#   ./deploy/scripts/deploy-helm.sh --image-tag 1.12.0 --event papita-helm-template
#   ./deploy/scripts/deploy-helm.sh --dry-run
#
# Env (CI sets these from workflow inputs / secrets):
#   PAPITA_HUB_DISPATCH_TOKEN  required (or GH_TOKEN with dispatch rights to hub)
#   PAPITA_CLIENT_ID           default: piggies-vetpharma-track
#   PAPITA_HUB_REPO            default: Elmorralito/papita-terraform-proxmox-lab
#   GITHUB_REPOSITORY          client repo (default: detect via `gh repo view`)
#   GITHUB_SHA                 fallback ref when --ref omitted
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"

CLIENT_ID="${PAPITA_CLIENT_ID:-piggies-vetpharma-track}"
HUB_REPO="${PAPITA_HUB_REPO:-Elmorralito/papita-terraform-proxmox-lab}"
HUB_EVENT="papita-helm-upgrade"
IMAGE_TAG=""
REF=""
DRY_RUN=0

log() {
  printf '%s %s\n' "$1" "$2"
}

die() {
  log "ERROR" "$1"
  exit 1
}

usage() {
  cat <<'EOF'
Request a Helm deploy (or template dry-run) on the Papita hub.

This repo never holds a cluster kubeconfig. Live helm upgrade runs on the hub
after repository_dispatch (see .papita/helm.yaml + docs/multi-repo-helm-deploy.md).
papita-helm-deploy.yml calls this script; you can also run it locally with gh auth.

Usage:
  ./deploy/scripts/deploy-helm.sh
  ./deploy/scripts/deploy-helm.sh --image-tag latest
  ./deploy/scripts/deploy-helm.sh --image-tag 1.12.0 --ref v1.12.0
  ./deploy/scripts/deploy-helm.sh --image-tag 1.12.0 --event papita-helm-template
  ./deploy/scripts/deploy-helm.sh --dry-run

Env:
  PAPITA_HUB_DISPATCH_TOKEN  required unless --dry-run (or GH_TOKEN)
  PAPITA_CLIENT_ID           default: piggies-vetpharma-track
  PAPITA_HUB_REPO            default: Elmorralito/papita-terraform-proxmox-lab
  GITHUB_REPOSITORY          client repo (default: detect via gh repo view)
  GITHUB_SHA                 fallback ref when --ref omitted
EOF
}

normalize_image_tag() {
  local raw="$1"
  local tag="${raw#v}"
  [[ -n "${tag}" ]] || die "image_tag is empty after normalizing '${raw}'"
  printf '%s' "${tag}"
}

resolve_repository() {
  if [[ -n "${GITHUB_REPOSITORY:-}" ]]; then
    printf '%s' "${GITHUB_REPOSITORY}"
    return 0
  fi
  if command -v gh >/dev/null 2>&1; then
    local repo
    repo="$(gh repo view --json nameWithOwner --jq .nameWithOwner 2>/dev/null || true)"
    if [[ -n "${repo}" ]]; then
      printf '%s' "${repo}"
      return 0
    fi
  fi
  if ((DRY_RUN)); then
    printf '%s' "Elmorralito/Piggies-VetPharma-Track"
    return 0
  fi
  die "set GITHUB_REPOSITORY or run from a cloned GitHub repo with gh auth"
}

resolve_ref() {
  if [[ -n "${REF}" ]]; then
    printf '%s' "${REF}"
    return 0
  fi
  if [[ -n "${GITHUB_SHA:-}" ]]; then
    printf '%s' "${GITHUB_SHA}"
    return 0
  fi
  git rev-parse HEAD
}

resolve_token() {
  if [[ -n "${PAPITA_HUB_DISPATCH_TOKEN:-}" ]]; then
    printf '%s' "${PAPITA_HUB_DISPATCH_TOKEN}"
    return 0
  fi
  if [[ -n "${GH_TOKEN:-}" ]]; then
    printf '%s' "${GH_TOKEN}"
    return 0
  fi
  die "PAPITA_HUB_DISPATCH_TOKEN (or GH_TOKEN) is required"
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --image-tag)
        [[ $# -ge 2 ]] || die "--image-tag requires a value"
        IMAGE_TAG="$2"
        shift 2
        ;;
      --ref)
        [[ $# -ge 2 ]] || die "--ref requires a value"
        REF="$2"
        shift 2
        ;;
      --event)
        [[ $# -ge 2 ]] || die "--event requires a value"
        HUB_EVENT="$2"
        shift 2
        ;;
      --client-id)
        [[ $# -ge 2 ]] || die "--client-id requires a value"
        CLIENT_ID="$2"
        shift 2
        ;;
      --hub-repo)
        [[ $# -ge 2 ]] || die "--hub-repo requires a value"
        HUB_REPO="$2"
        shift 2
        ;;
      --dry-run)
        DRY_RUN=1
        shift
        ;;
      -h | --help | help)
        usage
        exit 0
        ;;
      *)
        usage
        die "unknown argument: $1"
        ;;
    esac
  done
}

dispatch() {
  local token="$1"
  local repo="$2"
  local ref="$3"
  local tag="$4"

  case "${HUB_EVENT}" in
    papita-helm-upgrade | papita-helm-template) ;;
    *) die "unsupported hub event: ${HUB_EVENT} (use papita-helm-upgrade|papita-helm-template)" ;;
  esac

  log "INFO" "client_id=${CLIENT_ID} hub=${HUB_REPO} event=${HUB_EVENT}"
  log "INFO" "repository=${repo} ref=${ref} image_tag=${tag}"

  if ((DRY_RUN)); then
    log "INFO" "dry-run: skipping repository_dispatch"
    return 0
  fi

  [[ -n "${token}" ]] || die "PAPITA_HUB_DISPATCH_TOKEN (or GH_TOKEN) is required"
  command -v gh >/dev/null 2>&1 || die "gh CLI is required"

  GH_TOKEN="${token}" gh api "repos/${HUB_REPO}/dispatches" \
    -f "event_type=${HUB_EVENT}" \
    -f "client_payload[client_id]=${CLIENT_ID}" \
    -f "client_payload[repository]=${repo}" \
    -f "client_payload[sha]=${ref}" \
    -f "client_payload[image_tag]=${tag}"

  log "INFO" "Dispatched ${HUB_EVENT} for ${CLIENT_ID}@${ref} tag=${tag}"
}

main() {
  parse_args "$@"
  local tag repo ref token=""
  repo="$(resolve_repository)"
  ref="$(resolve_ref)"
  if [[ -z "${IMAGE_TAG}" ]]; then
    if [[ "${ref}" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
      IMAGE_TAG="${ref#v}"
    else
      IMAGE_TAG="latest"
    fi
  fi
  tag="$(normalize_image_tag "${IMAGE_TAG}")"
  if [[ "${IMAGE_TAG}" != "${tag}" ]]; then
    log "INFO" "Normalized image_tag: ${IMAGE_TAG} -> ${tag}"
  fi
  if ((!DRY_RUN)); then
    token="$(resolve_token)"
  fi
  dispatch "${token}" "${repo}" "${ref}" "${tag}"
}

main "$@"
