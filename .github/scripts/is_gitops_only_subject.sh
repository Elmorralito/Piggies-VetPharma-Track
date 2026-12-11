#!/usr/bin/env bash
# Exit 0 when the commit subject is a GitOps-only pin bump from argo-prod-deploy.yml.
# Exit 1 for every other subject (including empty).
#
# Usage: is_gitops_only_subject.sh "<commit subject>"
set -euo pipefail

subject="${1-}"
if [[ "${subject}" =~ ^chore\(gitops\): ]]; then
  exit 0
fi
exit 1
