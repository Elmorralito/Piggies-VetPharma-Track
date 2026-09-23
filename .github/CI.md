# Continuous integration

GitHub Actions and local hooks for **piggies_vetpharma_track**.

| Constant                       | Value                                                          |
| ------------------------------ | -------------------------------------------------------------- |
| Python                         | 3.14 (`.python-version`)                                       |
| Package manager                | [Poetry](https://python-poetry.org/) (`poetry.lock` committed) |
| Application package            | `modules/backend` (`piggies-vetpharma-track-backend`)          |
| Frontend                       | `modules/frontend` (Next.js; Node 22)                          |
| PostgreSQL (unittests service) | `postgres:16-alpine` (`piggies` / `piggies` / `piggies_test`)  |

**Related:** [`.pre-commit-config.yaml`](../.pre-commit-config.yaml) · [`docs/strategy.md`](../docs/strategy.md)

## Workflows

| Workflow              | File                     | When                                              | Purpose                                                              |
| --------------------- | ------------------------ | ------------------------------------------------- | -------------------------------------------------------------------- |
| Code Quality Control  | `quality-control.yml`    | PR + push `main` (skips `docs/**`); Mon 07:00 UTC | pre-commit lint/format                                               |
| Unittests Python      | `unittests-python.yml`   | PR + push `main` (skips `docs/**`); Mon 07:00 UTC | domain 90% gate, OpenAPI snapshot, atomicity suite, pytest + Codecov |
| Secret Scan           | `gitleaks.yml`           | **Disabled** (manual `workflow_dispatch` only)    | Full-history secrets                                                 |
| Supply Chain Check    | `supply-chain-check.yml` | Deps/workflow paths; Mon 08:00 UTC                | `poetry check --lock` + `pip-audit`                                  |
| CodeQL Python         | `codeql.yml`             | **Disabled** (manual `workflow_dispatch` only)    | Python SAST                                                          |
| Trivy Security Scan   | `trivy.yml`              | **Disabled** (manual `workflow_dispatch` only)    | Filesystem CVE + misconfig SARIF                                     |
| Bash Security         | `bash-security.yml`      | PR on `.github/scripts/**`                        | ShellCheck security codes + Semgrep                                  |
| Branch sync with main | `branch-sync.yml`        | All PRs                                           | Fail if head is behind `origin/main`                                 |
| Frontend Quality      | `frontend-quality.yml`   | PR + push `main` on `modules/frontend/**`         | ESLint, tsc, Next build, Playwright smoke                            |
| Papita Helm (fixture) | `papita-helm.yml`        | PR/push on `.papita/helm.yaml` + `deploy/helm/**` | Hub `reusable-helm` lint/template (no cluster)                       |
| Papita Helm deploy    | `papita-helm-deploy.yml` | **Manual** `workflow_dispatch` only               | `repository_dispatch` → hub upgrade (Environment `papita-lab-helm`)  |

Gitleaks, CodeQL, and Trivy are temporarily disabled because Code Scanning / required Action permissions are not available on the current GitHub plan. Re-enable their `pull_request` / `push` / `schedule` triggers when those features are available.

**Not skippable via label:** Bash Security, Supply Chain, Branch sync.

**Skippable:** `skip-quality` on a PR skips Code Quality Control, Unittests Python, and Frontend Quality.

## Local

```bash
poetry install --with dev
pre-commit install
pre-commit run --all-files
poetry run pytest --cov=modules/backend/src/piggies_vetpharma_track --cov-report=term-missing
poetry run pytest -m atomicity
UPDATE_OPENAPI_SNAPSHOT=1 poetry run pytest modules/backend/tests/contracts/test_openapi_contract.py  # only after approved contract changes
/bin/bash .github/scripts/supply_chain_check.sh
git fetch origin main
/bin/bash .github/scripts/branch_sync_check.sh
```

## Toolchain pins

| Component         | Pin                                                                   |
| ----------------- | --------------------------------------------------------------------- |
| Python            | 3.14 (`.python-version`; local pyenv / CI via `actions/setup-python`) |
| Poetry            | 2.4.3 (`snok/install-poetry@v1` via `.github/actions/setup-poetry`)   |
| checkout          | `actions/checkout@v7`                                                 |
| setup-python      | `actions/setup-python@v5`                                             |
| pre-commit action | `pre-commit/action@v3.0.1`                                            |
| Codecov           | `codecov/codecov-action@v7`                                           |
| Gitleaks          | `gitleaks/gitleaks-action` SHA-pinned v3                              |
| CodeQL / SARIF    | `github/codeql-action` SHA-pinned                                     |
| Trivy             | `aquasecurity/trivy-action` SHA-pinned v0.36.0                        |
