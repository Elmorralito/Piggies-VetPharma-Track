#!/usr/bin/env bash
# Skill entrypoint for preprod-deploy. Delegates to the canonical repo script so agents
# always invoke one path while logic stays in deploy/scripts/deploy-preprod.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
exec "${ROOT}/deploy/scripts/deploy-preprod.sh" "$@"
