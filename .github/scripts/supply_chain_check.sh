#!/usr/bin/env bash
# Validate project metadata and audit installed dependencies.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"

log() {
  printf '%s %s\n' "$1" "$2"
}

log "INFO" "Validating pyproject.toml / poetry.lock..."
poetry check --lock

log "INFO" "Checking workspace and module metadata..."
poetry run python - <<'PY'
from pathlib import Path
import tomllib

root = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
if root["project"]["name"] != "piggies-vetpharma-track":
    raise SystemExit(f"unexpected workspace name: {root['project']['name']}")

poetry_cfg = root.get("tool", {}).get("poetry", {})
if poetry_cfg.get("package-mode") is not False:
    raise SystemExit("expected tool.poetry.package-mode = false for the workspace root")

backend_dep = poetry_cfg.get("dependencies", {}).get("piggies-vetpharma-track-backend")
if not isinstance(backend_dep, dict) or backend_dep.get("path") != "modules/backend":
    raise SystemExit(
        "expected tool.poetry.dependencies.piggies-vetpharma-track-backend "
        "path = modules/backend"
    )

backend = tomllib.loads(Path("modules/backend/pyproject.toml").read_text(encoding="utf-8"))
name = backend["project"]["name"]
version = backend["project"]["version"]
if name != "piggies-vetpharma-track-backend":
    raise SystemExit(f"unexpected backend package name: {name}")
parts = version.split(".")
if len(parts) < 2 or not all(p.isdigit() for p in parts if p):
    raise SystemExit(f"invalid version: {version}")
print(f"ok: workspace={root['project']['name']} backend={name}=={version}")
PY

log "INFO" "Auditing installed dependencies..."
# Ephemeral tool — not a project runtime dependency.
poetry run python -m pip install --quiet pip-audit
poetry run pip-audit --desc on --skip-editable

log "INFO" "Supply chain checks completed."
