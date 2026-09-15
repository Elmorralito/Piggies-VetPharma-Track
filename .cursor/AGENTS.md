# piggies_vetpharma_track

Standalone veterinary and farm-supply inventory backend (FastAPI, hexagonal layout, PostgreSQL).

Canonical product language: [`docs/context.md`](../docs/context.md). Delivery: [`docs/strategy.md`](../docs/strategy.md).

Do not invent UI, carrier, or ML features for v1. Keep agent skills scoped to Python, Postgres, and inventory invariants.

## Stack

- Python 3.14, uv workspace; isolated package `piggies-vetpharma-track-backend` at `modules/backend` (import `piggies_vetpharma_track`)
- FastAPI presentation, application handlers, pure domain, SQLAlchemy/Alembic infrastructure
- Stock is derived from an append-only `input_transaction` ledger

## Commands

Use the repo uv env (`.venv`) as the default Python interpreter. Workspace setting: `.vscode/settings.json`. Prefer `uv run …` or `.venv/bin/python`.

```bash
uv sync --group dev
uv run pytest
pre-commit run --all-files
```

## Skills

Project skills live under `.agents/skills/` (`git-msg`, `token-manager`). Edit this file (and `CLAUDE.md`) under `.cursor/`; `.agents/` only symlinks them for other tools.
