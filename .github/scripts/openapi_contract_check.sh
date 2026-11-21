#!/usr/bin/env bash
# Fast OpenAPI v1 contract snapshot check for pre-commit and CI (NFR-5.4).
# Set UPDATE_OPENAPI_SNAPSHOT=1 to intentionally regenerate openapi.v1.json.
set -euo pipefail

export JWT_SECRET_KEY="${JWT_SECRET_KEY:-test-jwt-secret-key-minimum-32-characters}"
exec poetry run pytest \
  modules/backend/tests/contracts/test_openapi_contract.py \
  -o addopts='--import-mode=importlib -raq' \
  -q
