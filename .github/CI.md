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

| Workflow              | File                     | When                                                   | Purpose                                                                                   |
| --------------------- | ------------------------ | ------------------------------------------------------ | ----------------------------------------------------------------------------------------- |
| Code Quality Control  | `quality-control.yml`    | All PRs; Mon 07:00 UTC; manual                         | pre-commit lint/format (not re-run on `main` push)                                        |
| Unittests Python      | `unittests-python.yml`   | All PRs; Mon 07:00 UTC; manual                         | domain 90% gate, OpenAPI snapshot, atomicity suite, pytest + Codecov (not on `main` push) |
| Secret Scan           | `gitleaks.yml`           | **Disabled** (manual `workflow_dispatch` only)         | Full-history secrets                                                                      |
| Supply Chain Check    | `supply-chain-check.yml` | Deps/workflow paths; Mon 08:00 UTC                     | `poetry check --lock` + `pip-audit`                                                       |
| CodeQL Python         | `codeql.yml`             | **Disabled** (manual `workflow_dispatch` only)         | Python SAST                                                                               |
| Trivy Security Scan   | `trivy.yml`              | **Disabled** (manual `workflow_dispatch` only)         | Filesystem CVE + misconfig SARIF                                                          |
| Bash Security         | `bash-security.yml`      | PR on `.github/scripts/**`                             | ShellCheck security codes + Semgrep                                                       |
| Branch sync with main | `branch-sync.yml`        | All PRs                                                | Fail if head is behind `origin/main`                                                      |
| Frontend Quality      | `frontend-quality.yml`   | All PRs; manual                                        | ESLint, tsc, unit, Next build, Playwright smoke (not re-run on `main` push)               |
| Papita Helm (fixture) | `papita-helm.yml`        | PR/push on `.papita/helm.yaml` + `deploy/helm/**`      | Hub `reusable-helm` lint/template (no cluster)                                            |
| Papita Helm deploy    | `papita-helm-deploy.yml` | After `docker-release` on a `v*` tag; manual           | Runs `deploy/scripts/deploy-helm.sh` → hub upgrade (Environment `papita-lab-helm`)        |
| Checkov IaC Scan      | `checkov.yml`            | PR + push `main` on Helm / Dockerfile / checkov config | checkov pre-commit hook (manual stage) vs `deploy/helm/.checkov.baseline`                 |
| Semantic Release      | `release.yml`            | Push `main` (every merge); manual                      | Gate: merged PR rollup + every check green, then Conventional Commits → `vX.Y.Z` tag      |
| Publish images        | `docker-release.yml`     | Push `v*` tag; manual                                  | Build + push backend/frontend images to GHCR                                              |

Gitleaks, CodeQL, and Trivy are temporarily disabled because Code Scanning / required Action permissions are not available on the current GitHub plan. Re-enable their `pull_request` / `push` / `schedule` triggers when those features are available.

**Not skippable via label:** Bash Security, Supply Chain, Branch sync.

**Skippable:** `skip-quality` on a PR skips Code Quality Control, Unittests Python, and Frontend Quality. `skip-scan-image` skips Checkov IaC Scan (push to `main` still scans).

## Pre-commit: Helm + Dockerfiles

Code Quality Control runs every hook below on each PR except `checkov`, which is a manual-stage hook run on PRs by `checkov.yml` (it needs Docker and is slower).

| Hook                                 | Scope                        | Config                                      | Purpose                                                                                                        |
| ------------------------------------ | ---------------------------- | ------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `hadolint`                           | `**/Dockerfile`              | `.hadolint.yaml`                            | Dockerfile best practices + security; warnings fail                                                            |
| `helm-docs-built`                    | chart `values.yaml` / gotmpl | `deploy/helm/*/README.md.gotmpl`            | Regenerates chart `README.md` values table from `# --` comments                                                |
| `helm-validate`                      | `deploy/helm/**`             | `.github/scripts/helm_validate.sh`          | `helm lint --strict` + `helm template \| kubeconform -strict` per values file (`values.yaml`, `values.*.yaml`) |
| `checkov` (manual)                   | Dockerfiles + chart          | `.checkov.yaml`                             | Deep IaC scan (Docker image bundles helm); fails only on findings not in `deploy/helm/.checkov.baseline`       |
| `openapi-contract`                   | backend API routers/schemas  | `.github/scripts/openapi_contract_check.sh` | Verifies `openapi.v1.json` matches live FastAPI schema before commit (NFR-5.4)                                 |
| `yamllint`, `check-yaml`, `prettier` | YAML (not `templates/`)      | `.yamllint`                                 | Style / syntax; Helm templates are excluded (Go templating is not YAML)                                        |

```bash
pre-commit run hadolint --all-files
pre-commit run helm-validate --all-files                  # first run compiles helm + kubeconform (~2 min, then cached)
pre-commit run helm-docs-built --all-files                # commit the regenerated chart README.md
pre-commit run checkov --hook-stage manual --all-files    # needs Docker
KUBERNETES_VERSION=1.31.0 pre-commit run helm-validate --all-files  # pin schemas to the cluster version
```

**Maintaining**

- **Bump revs:** `pre-commit autoupdate` (monthly), review the diff, run `pre-commit run --all-files`. Autoupdate does **not** touch local hooks: bump `helm-validate` `additional_dependencies` and the `checkov` image tag by hand.
- **Helm version:** keep `helm.sh/helm/v3/cmd/helm@…` equal to the hub `reusable-helm.yml` `helm_version` default (3.16.4) so local lint matches `papita-helm.yml`.
- **Chart docs:** edit `README.md.gotmpl` (prose) or `values.yaml` `# --` comments (table), never `README.md`. The generated README is excluded from prettier, which would otherwise re-align its tables and loop with helm-docs.
- **New chart / overlay:** any `deploy/helm/<chart>/Chart.yaml` and `values.<env>.yaml` is picked up automatically; add a `README.md.gotmpl` to the chart.
- **False positives:** hadolint — `# hadolint ignore=DLxxxx` on the line above, with a reason comment; checkov — add to `skip-check` in `.checkov.yaml` with a reason. Never ignore a rule repo-wide without a comment. Audit ignores quarterly.
- **checkov baseline:** `deploy/helm/.checkov.baseline` records existing chart-hardening debt (securityContext, resource limits, SA token automount, NetworkPolicy, image digests), so PRs fail only on new findings. After fixing debt, shrink it — never regenerate it to hide a new finding:

  ```bash
  docker run --rm -u "$(id -u):$(id -g)" -v "$PWD:/src" -w /src bridgecrew/checkov:3.3.19 \
    --config-file .checkov.yaml --create-baseline --directory deploy/helm
  ```

- **Troubleshooting:** `pre-commit clean` then `pre-commit install --install-hooks`; kubeconform downloads schemas, so `helm-validate` needs network.

## Releases

`release.yml` runs [python-semantic-release](https://python-semantic-release.readthedocs.io/) in **tag-only** mode (config: `[tool.semantic_release]` in `pyproject.toml`). It tags the merged `main` commit and creates a GitHub Release; it does not commit version bumps or a changelog back to `main`. After a successful tag it dispatches `docker-release.yml` at that tag.

**Main push gate:** Unittests Python, Code Quality Control, and Frontend Quality do **not** re-run on `push` to `main`. Before tagging, `release.yml` runs [`.github/scripts/assert_merged_pr_checks_green.sh`](scripts/assert_merged_pr_checks_green.sh):

1. Resolve the squash/merge commit’s associated PR (must be merged). If `GET …/commits/{sha}/pulls` is empty, fall back to parsing `Merge pull request #N` / `(#N)` from the commit subject.
2. Require GraphQL `statusCheckRollup.state == SUCCESS`.
3. Require **every** GraphQL rollup context on the PR head to be green (`CheckRun` completed+success, `StatusContext` success). Uses GraphQL only (`checks:read`); Checks REST `check-runs` 403s for `GITHUB_TOKEN` even with `checks:write`.
4. Require these jobs to be present and green: Unittests Python, Code Quality Control, Frontend Quality, Branch sync (`Not behind main`).

If any step fails, **no release tag is published**. Direct pushes to `main` cannot release. The next green PR merge re-runs the release job and can tag any pending `fix`/`feat` commits since the last tag (including work that landed via a direct push). `skip-quality` on a PR skips Unittests/QC/Frontend and therefore also blocks the release gate. Weekly scheduled / manual Unittests and QC remain available; Frontend Quality is manual-only outside PRs.

Automation only bumps **minor** and **patch**. Major versions are bumped manually (file versions + an annotated `vN.0.0` tag on `main`). The first automated release after `v0.1.0` is `v1.0.0` (`allow_zero_version = false`), matching the manual 1.0.0 file bump.

| Commit type (since last tag)                  | Bump                                            |
| --------------------------------------------- | ----------------------------------------------- |
| `feat!:` / `BREAKING CHANGE:` footer          | minor (capped by the workflow; major is manual) |
| `feat:`                                       | minor                                           |
| `fix:` / `perf:`                              | patch                                           |
| `chore:`, `ci:`, `docs:`, `refactor:`, others | no release                                      |

The tag is pushed with `GITHUB_TOKEN` (`contents: write`). Tags created by `GITHUB_TOKEN` do not fire other workflows' `push` triggers, so after a successful release the job explicitly `workflow_dispatch`es `docker-release.yml` at the new tag ref (`actions: write`). Manual `v*` tag pushes still trigger `docker-release.yml` via `on: push: tags` as before.

When that image publish runs on a tag, `docker-release.yml` then `workflow_dispatch`es `papita-helm-deploy.yml` at the same tag, with `image_tag` set to the version (`v` stripped) and `hub_event` `papita-helm-upgrade`. The deploy job still uses Environment `papita-lab-helm`, so a protected environment waits for approval before the hub upgrade. A manual run of `docker-release.yml` from a branch does not deploy. A manual `papita-helm-deploy` run can still pin another tag.

Dry run locally: `pipx run python-semantic-release==10.7.0 --noop version --print`.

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

### Deploy scripts

| Script                                                                      | Purpose                                                                                  |
| --------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| [`deploy/scripts/deploy-dev.sh`](../deploy/scripts/deploy-dev.sh)           | Local Compose stack (`up` / `down` / `logs` / `wait`)                                    |
| [`deploy/scripts/deploy-helm.sh`](../deploy/scripts/deploy-helm.sh)         | Dispatch Helm upgrade/template to Papita hub (used by `papita-helm-deploy.yml`)          |
| [`deploy/scripts/post-helm-smoke.sh`](../deploy/scripts/post-helm-smoke.sh) | Post-upgrade smoke (hub `reusable-helm` + manual); OpenAPI #203 + edge/in-cluster health |

```bash
./deploy/scripts/deploy-dev.sh up --build
PAPITA_HUB_DISPATCH_TOKEN=… ./deploy/scripts/deploy-helm.sh --ref main
PAPITA_HUB_DISPATCH_TOKEN=… ./deploy/scripts/deploy-helm.sh --image-tag 1.12.0 --ref v1.12.0
PAPITA_HUB_DISPATCH_TOKEN=… ./deploy/scripts/deploy-helm.sh --dry-run
# Actions: papita-helm-deploy uses Environment papita-lab-helm var PAPITA_HELM_IMAGE_TAG
# (default latest). Pass workflow input image_tag only to override (rollback/pin).
```

## Toolchain pins

| Component          | Pin                                                                   |
| ------------------ | --------------------------------------------------------------------- |
| Python             | 3.14 (`.python-version`; local pyenv / CI via `actions/setup-python`) |
| Poetry             | 2.4.3 (`snok/install-poetry@v1` via `.github/actions/setup-poetry`)   |
| checkout           | `actions/checkout@v7`                                                 |
| setup-python       | `actions/setup-python@v5`                                             |
| pre-commit action  | `pre-commit/action@v3.0.1`                                            |
| Codecov            | `codecov/codecov-action@v7`                                           |
| Gitleaks           | `gitleaks/gitleaks-action` SHA-pinned v3                              |
| CodeQL / SARIF     | `github/codeql-action` SHA-pinned                                     |
| Trivy              | `aquasecurity/trivy-action` SHA-pinned v0.36.0                        |
| hadolint           | `AleksaC/hadolint-py` v2.15.1 (pre-commit)                            |
| helm-docs          | `norwoodj/helm-docs` v1.14.2 (`helm-docs-built`)                      |
| Helm / kubeconform | `helm@v3.16.4` / `kubeconform@v0.8.0` (pre-commit golang env)         |
| checkov            | `bridgecrew/checkov:3.3.19` (pre-commit manual stage; `checkov.yml`)  |
| Semantic release   | `python-semantic-release/python-semantic-release` SHA-pinned v10.7.0  |
