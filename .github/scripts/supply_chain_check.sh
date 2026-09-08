#!/usr/bin/env bash
# Validate project metadata and audit installed dependencies.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"

log() {
  printf '%s %s\n' "$1" "$2"
}

log "INFO" "Validating pyproject.toml / uv.lock..."
uv lock --check

log "INFO" "Checking workspace and module metadata..."
uv run python - <<'PY'
from pathlib import Path
import tomllib

root = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
if root["project"]["name"] != "piggies-vetpharma-track":
    raise SystemExit(f"unexpected workspace name: {root['project']['name']}")
members = root.get("tool", {}).get("uv", {}).get("workspace", {}).get("members", [])
if "modules/backend" not in members:
    raise SystemExit(f"workspace members missing modules/backend: {members}")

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
uv run --with pip-audit pip-audit --desc on --skip-editable

log "INFO" "Supply chain checks completed."
