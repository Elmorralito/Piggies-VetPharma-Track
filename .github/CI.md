# Continuous integration

GitHub Actions and local hooks for **piggies_vetpharma_track**.

| Constant                       | Value                                                         |
| ------------------------------ | ------------------------------------------------------------- |
| Python                         | 3.14 (`.python-version`)                                      |
| Package manager                | [uv](https://docs.astral.sh/uv/) (`uv.lock` committed)        |
| Application package            | `modules/backend` (`piggies-vetpharma-track-backend`)         |
| PostgreSQL (unittests service) | `postgres:16-alpine` (`piggies` / `piggies` / `piggies_test`) |

**Related:** [`.pre-commit-config.yaml`](../.pre-commit-config.yaml) · [`docs/strategy.md`](../docs/strategy.md)

## Workflows

| Workflow              | File                     | When                                              | Purpose                              |
| --------------------- | ------------------------ | ------------------------------------------------- | ------------------------------------ |
| Code Quality Control  | `quality-control.yml`    | PR + push `main` (skips `docs/**`); Mon 07:00 UTC | pre-commit lint/format               |
| Unittests Python      | `unittests-python.yml`   | PR + push `main` (skips `docs/**`); Mon 07:00 UTC | pytest + coverage, Codecov           |
| Secret Scan           | `gitleaks.yml`           | **Disabled** (manual `workflow_dispatch` only)    | Full-history secrets                 |
| Supply Chain Check    | `supply-chain-check.yml` | Deps/workflow paths; Mon 08:00 UTC                | `uv lock --check` + `pip-audit`      |
| CodeQL Python         | `codeql.yml`             | **Disabled** (manual `workflow_dispatch` only)    | Python SAST                          |
| Trivy Security Scan   | `trivy.yml`              | **Disabled** (manual `workflow_dispatch` only)    | Filesystem CVE + misconfig SARIF     |
| Bash Security         | `bash-security.yml`      | PR on `.github/scripts/**`                        | ShellCheck security codes + Semgrep  |
| Branch sync with main | `branch-sync.yml`        | All PRs                                           | Fail if head is behind `origin/main` |

Gitleaks, CodeQL, and Trivy are temporarily disabled because Code Scanning / required Action permissions are not available on the current GitHub plan. Re-enable their `pull_request` / `push` / `schedule` triggers when those features are available.

**Not skippable via label:** Bash Security, Supply Chain, Branch sync.

**Skippable:** `skip-quality` on a PR skips Code Quality Control and Unittests Python.

## Local

```bash
uv sync --group dev
pre-commit install
pre-commit run --all-files
uv run pytest --cov=modules/backend/src/piggies_vetpharma_track --cov-report=term-missing
/bin/bash .github/scripts/supply_chain_check.sh
git fetch origin main
/bin/bash .github/scripts/branch_sync_check.sh
```

## Toolchain pins

| Component         | Pin                                                         |
| ----------------- | ----------------------------------------------------------- |
| Python            | 3.14 (`.python-version`; local Homebrew 3.14.x / CI via uv) |
| checkout          | `actions/checkout@v7`                                       |
| uv                | `astral-sh/setup-uv@v6`                                     |
| pre-commit action | `pre-commit/action@v3.0.1`                                  |
| Codecov           | `codecov/codecov-action@v7`                                 |
| Gitleaks          | `gitleaks/gitleaks-action` SHA-pinned v3                    |
| CodeQL / SARIF    | `github/codeql-action` SHA-pinned                           |
| Trivy             | `aquasecurity/trivy-action` SHA-pinned v0.36.0              |
