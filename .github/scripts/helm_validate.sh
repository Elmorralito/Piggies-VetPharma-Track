#!/usr/bin/env bash
# helm lint --strict + helm template | kubeconform for every chart under deploy/helm,
# once with values.yaml and once per values.<env>.yaml overlay.
# Binaries come from the pre-commit golang env (see .pre-commit-config.yaml).
set -euo pipefail

log() {
  printf '%s %s\n' "$1" "$2"
}

CHART_ROOT="${CHART_ROOT:-deploy/helm}"
KUBERNETES_VERSION="${KUBERNETES_VERSION:-master}"

for bin in helm kubeconform; do
  if ! command -v "${bin}" >/dev/null 2>&1; then
    log "ERROR" "${bin} not found on PATH (run via: pre-commit run helm-validate --all-files)"
    exit 1
  fi
done

status=0
shopt -s nullglob

for chart_yaml in "${CHART_ROOT}"/*/Chart.yaml; do
  chart="$(dirname "${chart_yaml}")"
  release="$(basename "${chart}")"
  overlays=("")
  for overlay in "${chart}"/values.*.yaml; do
    overlays+=("${overlay}")
  done

  for overlay in "${overlays[@]}"; do
    values_args=()
    label="values.yaml"
    if [[ -n "${overlay}" ]]; then
      values_args=(--values "${overlay}")
      label="values.yaml + $(basename "${overlay}")"
    fi

    log "INFO" "${chart} (${label})"
    if ! helm lint --strict "${chart}" ${values_args[@]+"${values_args[@]}"}; then
      status=1
      continue
    fi
    if ! helm template "${release}" "${chart}" ${values_args[@]+"${values_args[@]}"} |
      kubeconform -strict -summary -ignore-missing-schemas \
        -kubernetes-version "${KUBERNETES_VERSION}" -; then
      status=1
    fi
  done
done

exit "${status}"
