#!/usr/bin/env bash
# Skill entrypoint for preprod-deploy. Delegates to the canonical repo script so agents
# always invoke one path while logic stays in deploy/scripts/deploy-preprod.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"

# Default to the lab admin kubeconfig when unset — the current-context SA
# (e.g. piggies-deploy) is often prod-scoped and cannot manage preprod.
if [[ -z "${PREPROD_KUBECONFIG:-}" && -z "${KUBECONFIG:-}" ]]; then
  _default_kc="${HOME}/.kube/k8s-ha-admin.conf"
  if [[ -f "${_default_kc}" ]]; then
    export PREPROD_KUBECONFIG="${_default_kc}"
  fi
  unset _default_kc
fi

exec "${ROOT}/deploy/scripts/deploy-preprod.sh" "$@"
