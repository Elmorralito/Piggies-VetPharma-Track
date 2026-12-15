# piggies_vetpharma_track

Standalone veterinary and farm-supply inventory (FastAPI backend + Next.js workbench).

Canonical product language: [`docs/context.md`](../docs/context.md). Delivery: [`docs/strategy.md`](../docs/strategy.md).

Do not invent carrier integrations or ML forecasting for v1. UI lives in `modules/frontend` and must not store JWTs in `localStorage`, auto-pick VFDs, or auto-approve replenishment.

## Stack

- Python 3.14, Poetry workspace; package `piggies-vetpharma-track-backend` at `modules/backend` (import `piggies_vetpharma_track`)
- FastAPI presentation, application handlers, pure domain, SQLAlchemy/Alembic infrastructure
- Next.js App Router frontend at `modules/frontend` with httpOnly BFF session cookie
- Stock is derived from an append-only `input_transaction` ledger

## Commands

Use the repo Poetry env (`.venv`, `poetry.toml` in-project) as the default Python interpreter. Prefer `poetry run …` or `.venv/bin/python`.

```bash
poetry install --with dev
poetry run pytest
pre-commit run --all-files
cd modules/frontend && npm install && npm run lint && npm run typecheck
```

## Skills

Project skills live under `.agents/skills/` (`git-msg`, `token-manager`, `preprod-deploy`). Pre-prod: invoke `.agents/skills/preprod-deploy/scripts/deploy-preprod.sh` (wraps `deploy/scripts/deploy-preprod.sh`); supports `--from-local` / `build-push`; never CI/prod; Proxmox MCP optional. Edit this file under `.cursor/`; `.agents/` only symlinks it for other tools. `.cursor/CLAUDE.md`, root `CLAUDE.md`, `AGENTS.md`, `.cursor/rules/papita/` and the framework skills are managed by `papita agents sync` (settings in `.papita/project.toml`); project rules go in `.cursor/rules/project/`.
