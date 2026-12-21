# Papita framework adoption — migration strategy

Status: **approved** (2026-12-14). Living status is in
[papita-adoption-state.md](./papita-adoption-state.md). Steps 0–7 and `papita.jobs` are on
`main` ([#311](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/311)). Step 8 Helm is
deferred in favor of Compose-on-Proxmox ([#298](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/298);
documented in [#297](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/297)). Epic
[#304](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/304) close-out is the manual
**`v2.0.0`** line. Historical
implementation-log headings below still say “uncommitted” for the original landing of each
step; see the [implementation log](#implementation-log).

This plan moves VetPharma Track onto the Papita framework (`papita-platform`, `@papita/*`,
`papita-app-lib`, the reusable workflows and the agent pack) following the framework's
[adopt-an-existing-repository guide](https://github.com/Elmorralito/papita-project-framework/blob/main/docs/guides/adopt-existing-repo.md).

## Ground rules

1. **No feature may break or be removed.** Every route under `/api/v1/*`, every page in the
   workbench, every auth flow (local password, Cognito Hosted UI and edge, Google/GitHub OAuth,
   personal API tokens), every worker and every Helm-deployed component keeps working. The
   framework replaces _plumbing_, never domain code (`domain/`, `application/`, routers' business
   behaviour, Alembic history).
2. **Compatibility first.** Every change is additive or shimmed. Local plumbing is deleted only
   after a parity test proves the framework version behaves the same.
3. **One step = one PR**, each leaves `main` releasable and can be the last one.
4. **"Breaking" means contract or tooling changes, not lost features.** The breaking items are
   listed in the [breaking-change register](#breaking-change-register); each one has a
   compatibility path.
5. Human approval before every commit, push, tag, release, deploy, migration on a shared DB,
   and every edit to `.github/workflows/`, `deploy/`, `.papita/`, `.cursor/hooks.json` or
   `agents.lock.json`.

## Phase 1 — Diagnosis (baseline, 2026-12-14)

### Framework pin

| Item                   | Finding                                                                                      |
| ---------------------- | -------------------------------------------------------------------------------------------- |
| Framework release tags | **None.** `papita-platform` and `@papita/*` are `0.1.0`, unreleased; `main` is the only ref. |
| Consequence            | The "one tag `vX.Y.Z` for every artifact" rule cannot be met yet. See decision **D1**.       |
| `papita` CLI           | Not installed globally; run from the framework checkout's Poetry venv for this diagnosis.    |

### `papita doctor secrets --root .` — exit 1

No credentials were found (no tokens, keys or passwords), so **no rotation is required**. All
findings are personal data or infrastructure identifiers. The first count in this section was
taken from truncated output; the full baseline also includes live config under `deploy/` and
`.papita/helm.yaml` (private IPs, Cognito pool ids, a tailnet hostname), `.env.example`
(Cognito pool id in comments), tracked `.impeccable/critique/*.md` (local paths) and the
untracked `.impeccable/hook.cache.json`.

| Area                                                                     | Findings                                     | Plan                                                               |
| ------------------------------------------------------------------------ | -------------------------------------------- | ------------------------------------------------------------------ |
| `docs/*.md` (AI research, preprod, multi-repo deploy)                    | private IPs and tailnet hostnames            | replace with `192.0.2.x` / `<LAB_DOMAIN>` placeholders             |
| `modules/backend/tests/**` (admin users, receipt totals, AI clients)     | email addresses, private IPs in fixtures     | build fixture values at runtime or use `example.com` / `192.0.2.x` |
| `modules/backend/.../infrastructure/auth/cognito_admin.py:194`           | a real-looking Cognito pool id in a comment  | replace with `<region>_<pool-id>`                                  |
| `modules/frontend/e2e/login.spec.ts`, `scripts/capture-manual-shots.mjs` | email addresses                              | `example.com` fixtures                                             |
| `modules/frontend/src/content/help/{en_US,es_LATAM}.ts:176`              | a contact email shown in the in-app help     | **user-visible content** — decision **D7**                         |
| `utils/prod_bootstrap_<tenant>.py`                                       | operator email, tenant name in the file name | move the values to env/CLI args; keep the script's behaviour       |
| `info/` (untracked, git-ignored local virtualenv)                        | local paths, email                           | not tracked; scanner noise — framework gap **G1**                  |

### `papita doctor project --root .` — exit 1 (38 errors, 2 warnings)

| Finding                                                                                                                                           | Count | Step |
| ------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- |
| Actions not pinned to a commit SHA (`actions/checkout@v7`, `docker/*`, `codecov`, composite `setup-poetry`, reusable `reusable-helm.yml@main`)    | 31    | 2    |
| Missing top-level `permissions:` (`codeql`, `frontend-quality`, `gitleaks`, `quality-control`, `supply-chain-check`, `trivy`, `unittests-python`) | 7     | 2    |
| `secrets: inherit` in `papita-helm.yml`                                                                                                           | 1     | 2    |
| Missing `.github/CODEOWNERS`, `SECURITY.md` (warnings)                                                                                            | 2     | 1    |

### `papita versions check` — exit 1

Manifests disagree: `deploy/helm/piggies-vetpharma/Chart.yaml=0.2.2`, root `pyproject.toml=1.0.0`,
`modules/backend/pyproject.toml=1.0.0`, `modules/frontend/package.json=1.0.0`. The released line
is the git tag `v1.48.0` (python-semantic-release, tag-only). See decision **D2**.

### Inventory: what the framework would replace

| Area                     | Today                                                                                                                                                              | Framework                                                                                                   | Fit                                                                                            |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Settings                 | `pydantic-settings` `Settings`, 52 fields, unprefixed env names, `jwt_secret_key` as `str` with a length check                                                     | `PlatformSettings` (`PAPITA_` prefix by default, overridable), `SecretStr` + `require_secret`               | good; keep env names (D4)                                                                      |
| Errors                   | ~80 handlers in `presentation/api/errors.py`, body `{"error": {error_code, message, details}}`; `HTTPException` / validation errors fall back to `{"detail": ...}` | `ErrorRegistry` + envelope with `correlation_id`                                                            | **near-identical**; adds `correlation_id`; `{"detail"}` cases become envelopes (D6)            |
| Logging                  | `SecretRedactingFilter` + `CorrelationContextFilter`, plain formatter                                                                                              | `configure_logging()` JSON + redaction                                                                      | good; needs a context bridge (V2)                                                              |
| App factory / middleware | own `create_app`, only `CorrelationMiddleware` (`X-Correlation-ID`, `Idempotency-Key`)                                                                             | `papita.web.create_app`: correlation → body limit → security headers → trusted host → CORS → CSRF → metrics | good; same header names                                                                        |
| Health                   | `/health/live`, `/health/ready` (DB + Redis), `/health` summary with SLI metrics                                                                                   | `/health/live`, `/health/ready` via `HealthRegistry`                                                        | keep `/health` summary as an app route                                                         |
| Data                     | sync SQLAlchemy 2 + psycopg, own `Base` + naming convention, `SqlAlchemyUnitOfWork`                                                                                | sync `build_engine`, `UnitOfWork`, `Base`, mixins                                                           | compatible; **do not** move models to framework `Base` (constraint renames over 115 revisions) |
| RLS                      | role `piggies_app` (`NOBYPASSRLS`), GUC `app.tenant_id`, 35+ tables forced RLS since `0023`                                                                        | `TenantSessionFactory` (`SET LOCAL ROLE` + `app.tenant_id`), `enable_tenant_rls`, `assert_rls_coverage`     | **same mechanism and GUC**; adopt the tests and session factory                                |
| Idempotency / outbox     | `idempotency_record` + advisory locks, `outbox_event` + pollers and Hatchet                                                                                        | `IdempotencyKey`, `PostgresIdempotencyStore`, `OutboxWriter`/`OutboxRelay`                                  | keep app tables; adopt route-policy test only                                                  |
| Frontend client          | `apiFetch` (in-flight GET dedupe, 5 s scoped cache, `Idempotency-Key`, `LOCAL_RATE_LIMITED`, `MODULE_DISABLED`), `ApiClientError`                                  | `createApiClient`, `ApiError`                                                                               | good behind the existing `apiFetch` facade                                                     |
| BFF                      | `/api/proxy/[...path]`, `vp_session` (httpOnly, `SameSite=Strict`), origin checks, 13 auth handlers                                                                | `createBffProxy`, cookie helpers, `checkTrustedSameOrigin`, `buildCsp`                                      | proxy and origin checks fit; CSP is strict-nonce (risk, step 7b)                               |
| Package manager          | npm + `package-lock.json`, Node 22 (Dockerfile, CI)                                                                                                                | pnpm only in reusable CI; framework `.node-version` 26                                                      | D3                                                                                             |
| CI                       | 15 workflows; required: unit tests, quality, frontend quality, branch sync                                                                                         | reusable `ci.yml` with one `CI gate`                                                                        | keep app-specific gates as extra jobs                                                          |
| Release                  | python-semantic-release, major capped to minor, GHCR, `argo-prod-deploy.yml` pushes `release/prod`                                                                 | `papita release`, `release.yml`/`deploy.yml`, preprod → prod with reviewers                                 | later (step 8)                                                                                 |
| Helm                     | own chart `0.2.2`: 7 Deployments, Postgres StatefulSet, migrate Job (hook or sync-wave), smoke PostSync, ESO `v1beta1`, 10 NetworkPolicies                         | `papita-app-lib`                                                                                            | **gaps G2–G5**; defer                                                                          |
| Agent layer              | `.cursor/{AGENTS.md,CLAUDE.md,hooks.json,rules,skills/impeccable,agents}`, `.agents/` symlinks, `.codex/`                                                          | `papita agents init`                                                                                        | one collision (`.cursor/CLAUDE.md`)                                                            |

### Feature surface that must stay green

- Backend: 184 OpenAPI paths under `/api/v1/*` (auth, authorization, admin, catalog, stock,
  compliance, feed mill/storage, transfers, counts, consumption tracking, insights + jobs,
  replenishment, procurement + receipt imports + PO attachments, purchase requests, ledger,
  search, tenant settings) plus `/health`, `/health/live`, `/health/ready`, `/openapi.json`.
- Frontend: every page under `src/app/(app)/**`, `login`, `login/select-tenant`, `logged-out`,
  `/docs`, `/openapi.json`, `/oidc/cognito-logout`, `/counts` redirect, 13 auth handlers, proxy.
- Workers: outbox, projector, scans, receipt-extract pollers; Hatchet realtime/heavy orchestrators.
- Deploy: lab + public edge + preprod + prod overlays, migrate Job, smoke Job.

### Test baseline (local)

| Suite                                                                      | Command                                                                                                                      | Result                                           |
| -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| Backend, no-Docker subset (domain, unit, architecture, contracts, package) | `.venv/bin/pytest --no-cov modules/backend/tests/{domain,unit,architecture,contracts} modules/backend/tests/test_package.py` | **388 passed**                                   |
| Backend, DB-backed (api, auth, persistence, observability, atomicity)      | needs Docker (testcontainers)                                                                                                | **not run locally** — CI is the gate             |
| Frontend typecheck / lint / unit                                           | `npm run typecheck && npm run lint && npm run test:unit`                                                                     | pass; lint 0 errors, 23 warnings; **77/77** unit |
| Playwright e2e (20 tests)                                                  | `npm run test:e2e`                                                                                                           | not run locally                                  |

Local frontend ran on Node 26; CI and the Dockerfile use Node 22.

## Phase 2 — Strategy

### Step 0 — Feature-parity guard (new, before any migration PR)

Lock today's behaviour in tests so every later step proves "nothing broke".

- `modules/backend/tests/architecture/test_route_surface.py`: snapshot of every
  `(method, path)` from `app.openapi()` and `app.routes` (including `/health*`, `/openapi.json`);
  removals fail, additions need an explicit snapshot update.
- `modules/backend/tests/contracts/test_error_shapes.py`: for each registered domain exception,
  assert status code, `error_code` and `details` keys (the `correlation_id` key may be added).
- Keep `tests/contracts/openapi.v1.json` as is; later steps may only add to it.
- Frontend: a route-inventory unit test over `src/app/**/page.tsx` and `route.ts`.
- Done when: the new tests pass on today's `main` with no app changes.

### Step 1 — Hygiene

- Replace private IPs, tailnet hostnames and emails in tracked docs, tests and scripts with
  documentation ranges and `example.com` (test values built at runtime where scanners match).
- Cognito pool-id comment → placeholder. `utils/prod_bootstrap_<tenant>.py` → values from env
  or CLI flags, same behaviour; rename the file without the tenant name (D7 covers help content).
- Add `.env.*` + `!.env.example` to `.gitignore` (today only `.env` is ignored).
- Add `.github/CODEOWNERS` (covering `.cursor/hooks*`, `.claude/settings.json`,
  `agents.lock.json`, `.github/workflows/`, `deploy/`) and `SECURITY.md`.
- Done when: `papita doctor secrets --root .` and gitleaks are clean (G1 may need a framework fix
  or moving the local `info/` venv out of the repo tree).

### Step 2 — CI (two PRs)

- **2a, harden in place (no behaviour change):** SHA-pin every action with a `# vX` comment,
  add least-privilege `permissions:` to the 7 workflows, replace `secrets: inherit` in
  `papita-helm.yml` with explicit secrets and pin `reusable-helm.yml` to a SHA.
- **2b, add framework `ci.yml` alongside:** callers pinned to the framework SHA/tag (D1);
  `working-directory: modules/backend` (Poetry, `.python-version` 3.14 is supported),
  `modules/frontend` (needs pnpm, D3), chart `deploy/helm/piggies-vetpharma`. Carry over the
  app-specific gates as jobs feeding `CI gate`: critical-path coverage, OpenAPI contract check,
  atomicity suite, Playwright smoke, bash-security, checkov, supply-chain check.
- Run both CIs until green on several PRs, then make `CI gate` the only required check and
  retire the duplicated workflows (not the release/deploy ones; those move in step 8).
- Done when: `papita doctor project` reports no workflow findings and `CI gate` is required.

### Step 3 — Agent layer

- Move `.cursor/CLAUDE.md` content ("follow AGENTS.md") — it is covered by the managed file —
  then run `papita agents init --root . --adopt`.
- Keep `.cursor/AGENTS.md` (project-owned), `.cursor/rules/receipt-parser-changes.mdc` (move
  to `.cursor/rules/project/`), the Impeccable pack, `.agents/` symlinks, `.codex/hooks.json`
  and `modules/frontend/AGENTS.md`. The `hooks.json` merge keeps the Impeccable hook.
- `.papita/project.toml`: issue prefix and domains (D9); set `extra_components` to the
  components adopted in steps 4–7 (`web`, `data`, `auth`, `redis`, `jobs`, `testing`,
  `web-core`, `helm`), because auto-detection only finds `core`, `ci`, `cli`, `design`,
  `release` until code imports `papita.*`.
- Add `papita agents verify` to CI.
- Done when: `papita agents verify --root .` passes in CI.

### Step 4 — Backend core

- Dependency in `modules/backend/pyproject.toml`: `papita-platform` git dep at the pin (D1),
  extras `fastapi`, `metrics`, `sqlalchemy`, `postgres`, `redis`, `hatchet`. Installed versions
  already satisfy every framework range (V4).
- `Settings` extends `PlatformSettings`. Keep every existing env name (`DATABASE_URL`,
  `JWT_SECRET_KEY`, …): override `model_config` with `env_prefix=""` or accept both via
  `AliasChoices("PIGGIES_X", "X")` (D4). New framework fields (`ENVIRONMENT`, `ALLOWED_HOSTS`,
  `MAX_BODY_BYTES`, `DOCS_ENABLED`, `TRUSTED_PROXIES`) get defaults that reproduce today.
- Secrets (`jwt_secret_key`, OAuth client secrets, Cognito admin keys, `oauth_state_secret`)
  become `SecretStr` + `require_secret`; update call sites to `.get_secret_value()`. Preprod
  must boot with the real secret before prod (placeholder/length rules may be stricter).
- Domain errors: register the ~80 mappings in an `ErrorRegistry` (same status, `error_code`,
  `details`); bodies gain `correlation_id` (additive; the frontend ignores unknown keys).
- Logging: call `configure_logging()`; keep the app redaction filter until the framework
  redaction is shown to mask PG DSN passwords and tokens the same way.
- Done when: step-0 parity tests and the full backend suite pass; every error body has the
  envelope shape.

### Step 5 — Web layer (breaking, see register)

- Build the app with `papita.web.create_app(settings, routers=[...], api_prefix="/api",
health=HealthRegistry(...), error_registry=...)`; routers are passed unchanged.
- Delete `CorrelationMiddleware` only together with a **context bridge** that copies the
  framework's correlation/idempotency context into `request_context` contextvars (V2), so log
  lines and the `IdempotencyGate` keep their ids.
- Health: DB `SELECT 1` and the conditional Redis ping move into `HealthRegistry`; the `/health`
  summary (public + bearer SLI view) stays an app-owned route added after `create_app`.
- Docs: keep the session-gated `/docs` in the workbench. Serve `/openapi.json` from an
  app-owned route (or point `modules/frontend/src/app/openapi.json/route.ts` at
  `/api/openapi.json`) — D5.
- Settings that reproduce today: `max_body_bytes = 16 MiB` (10 MiB base64 receipt PDFs and PO
  attachments, the framework default 1 MiB would break uploads for API-token clients);
  `cors_origins = []` (same-origin BFF); `csrf=None` (bearer-only API; CSRF lives in the BFF);
  `allowed_hosts` = backend Service DNS names used as `API_ORIGIN` plus ingress hosts in every
  overlay (a missing host returns 400 on everything except `/health*`); `metrics="off"` until
  the chart exposes port 9100 to the scraper (step 8).
- Done when: parity tests pass, health/metrics/security-header tests pass, preprod behaves the
  same (login every provider, receipt PDF upload, PO attachment, insights, downloads).

### Step 6 — Data layer (no schema change)

- Wrap tenant sessions with `TenantSessionFactory(app_role="piggies_app",
setting_name="app.tenant_id")` behind the existing `set_tenant_rls_context()` call sites.
- Keep the app `Base`, naming convention, idempotency and outbox tables.
- Add `assert_rls_coverage` (every `tenant_id` table), `assert_layer_imports`
  (domain → application → infrastructure/presentation) and the route-policy test for
  `Idempotency-Key` on unsafe routes, with today's exemptions listed with reasons.
- Done when: the three architecture tests pass and preprod runs on the `piggies_app` role.

### Step 7 — Frontend (two PRs)

- **7a, client:** pnpm (D3); install `@papita/web-core` and `@papita/next-bff` at the pin.
  Re-implement `apiFetch`/`apiFetchBlob` on `createApiClient` **keeping the same exports and
  behaviour** (in-flight dedupe, 5 s user/tenant-scoped GET cache and invalidation,
  `LOCAL_RATE_LIMITED`, `MODULE_DISABLED`, `retry_after_seconds`). `ApiClientError` becomes a
  thin subclass of `ApiError` (`status`, `errorCode`, `details`). Proxy route on
  `createBffProxy` keeping `vp_session`, `SameSite=Strict`, the 1 MiB cap, `/api/v1` mapping and
  cookie clearing on session-ending codes. Origin checks on `checkTrustedSameOrigin`.
  Auth handlers (Cognito, OAuth) stay as they are in this migration.
- **7b, CSP:** `buildCsp` is nonce-based and strict; today's CSP allows `'unsafe-inline'` and
  `'unsafe-eval'` and the docs page loads Swagger UI from a CDN. Only switch after a Playwright
  pass over every page; otherwise keep the static CSP (no feature loss either way).
- Done when: typecheck, lint, 77+ unit tests, 20 e2e tests (login CSRF, open redirect, help,
  insights, receipt intake) pass.

### Step 8 — Deploy and release (deferred)

`papita-app-lib` cannot render today's chart without losing components:

- **G2** no StatefulSet / `volumeClaimTemplates` (in-cluster Postgres for lab/preprod).
- **G3** no `initContainers` (`wait-for-postgres` before migrations).
- **G4** no non-hook migration Job with the Argo sync-wave switch.
- **G5** emits ExternalSecrets `v1`; the cluster objects today are `v1beta1`.

Raise G2–G5 as framework issues (extension points, not vendored patches). Until then, keep the
app chart and `argo-prod-deploy.yml`; only add `papita versions` alignment and the framework
`release.yml`/`deploy.yml` once the chart moves. `.papita/helm.yaml` (hub request) stays.

Superseded direction: the lab is moving from K8s to Compose on Proxmox guests
(`deploy_target=compose-pve`), which replaces the chart instead of porting it. The plan is
`docs/migration/compose-pve-migration.md`
([#298](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/298)); G2–G5 only matter if the
app stays on `deploy_target=helm`.

### Breaking-change register

| #   | Change                                                                                                                                                                                                                                      | Who notices                                                                    | Compatibility path                                                                                                                                                                                                             |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| B1  | Non-domain errors (404 unknown route, 405, 422 validation, 429 throttles) return the envelope instead of `{"detail": ...}`                                                                                                                  | API-token clients that parse `detail`                                          | frontend already reads only the envelope; document in release notes (D6)                                                                                                                                                       |
| B2  | Error bodies gain `correlation_id`                                                                                                                                                                                                          | nobody (additive)                                                              | —                                                                                                                                                                                                                              |
| B3  | Security headers on API responses (`CSP default-src 'none'`, `X-Frame-Options`, `Cache-Control: no-store` under `/api`)                                                                                                                     | direct browser use of backend JSON                                             | workbench goes through the BFF; downloads are fetched as blobs                                                                                                                                                                 |
| B4  | Trusted-host check outside local/CI                                                                                                                                                                                                         | misconfigured overlays                                                         | Code done: `ALLOWED_HOSTS` takes a JSON list or a comma-separated string, and preprod/prod refuse to boot without it. Preprod and prod overlays set `ENVIRONMENT` and `ALLOWED_HOSTS`; cluster sync is a separate deploy gate. |
| B5  | Backend docs move to `/api/docs` / `/api/openapi.json`, off in prod                                                                                                                                                                         | the workbench `/docs` page                                                     | app-owned `/openapi.json` route or frontend path change (D5)                                                                                                                                                                   |
| B6  | Correlation id format: hex without dashes (framework) vs UUID with dashes                                                                                                                                                                   | log queries                                                                    | both accepted from clients; dashboards match either                                                                                                                                                                            |
| B7  | npm → pnpm, Node pin                                                                                                                                                                                                                        | developers, Dockerfile, CI                                                     | one PR with README/AGENTS updates (D3)                                                                                                                                                                                         |
| B8  | Release tooling and version line                                                                                                                                                                                                            | maintainers                                                                    | D2                                                                                                                                                                                                                             |
| B9  | Process logs are JSON at INFO by default (framework `LOG_JSON=true`); before, only WARNING and above reached stderr                                                                                                                         | log pipelines and anyone grepping plain-text logs                              | set `LOG_JSON=false` for plain text; the API worker CLI keeps its own `basicConfig` until a later step                                                                                                                         |
| B10 | Readiness body becomes `{"status": "ok" \| "fail" \| "degraded", "checks": {...}}` (no `checked_at`; `redis` listed only when the session store enforces it). The `/health/live` and `/health/ready` OpenAPI summary and operationId change | monitors that read the body; generated clients that use the probe operationIds | status codes unchanged (200 ready, 503 when failing); deploy scripts and Helm probes check status only                                                                                                                         |
| B11 | Request bodies over `max_body_bytes` (16 MiB) get 413 `PAYLOAD_TOO_LARGE`; before, the API had no body limit                                                                                                                                | clients that upload more than 16 MiB                                           | 16 MiB covers the largest intended upload (receipt PDFs and PO attachments, base64 about 13.4 MiB)                                                                                                                             |
| B12 | Unhandled 500 message is `An unexpected error occurred.` (was `Internal server error.`); `error_code` `INTERNAL_ERROR` is unchanged                                                                                                         | anything that matches the message text                                         | match on `error_code`                                                                                                                                                                                                          |

### PR breakdown

Branch names follow `<type>/<PFX>-<NNN>-<slug>` once the issue prefix is set (D9).

| PR  | Title (Conventional Commit)                                              | Gate                                    |
| --- | ------------------------------------------------------------------------ | --------------------------------------- |
| 0   | `test: lock route and error-shape parity`                                | new tests green on today's `main`       |
| 1   | `security: scrub personal data and infra identifiers from tracked files` | doctor secrets clean                    |
| 2a  | `ci: pin actions to SHAs and add least-privilege permissions`            | doctor project: 0 workflow errors       |
| 2b  | `ci: add papita CI gate alongside existing workflows`                    | `CI gate` green                         |
| 3   | `chore(agents): adopt the papita agent pack`                             | `papita agents verify`                  |
| 4   | `refactor(api): adopt papita.core settings, errors and logging`          | parity + full suite                     |
| 5   | `feat(api)!: build the API with papita.web.create_app`                   | parity + preprod checklist              |
| 6   | `test(data): adopt RLS coverage, layer and route-policy assertions`      | architecture tests, preprod on app role |
| 7a  | `build(frontend)!: switch to pnpm and the papita web client`             | unit + e2e                              |
| 7b  | `feat(frontend): nonce-based CSP via @papita/next-bff` (optional)        | e2e over every page                     |
| 8   | deploy/release (after G2–G5)                                             | chart lint, kubeconform, preprod sync   |

PR 5 carries the `BREAKING CHANGE:` footer (B1, B3–B6); PR 7a carries B7.

### Rollback

Every step is a revertable PR with no schema change. Step 5 reverts by restoring the previous
`create_app` (kept until one release after the switch). Step 6 changes no DDL. RLS role switch
is already live today, so no second DB deploy is needed.

## Phase 3 — Validation of this strategy (run 2026-12-14)

| #   | Check                                                                                                                              | Result                                                                                                                                                                                                                                                                              |
| --- | ---------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| V1  | Built the current app and a `papita.web.create_app` app from the same 35 routers (throwaway spike, no repo change) and diffed them | **184/184 `/api/v1/*` OpenAPI paths identical**; domain-error bodies byte-identical (e.g. 401 `INVALID_TOKEN`); `/health/live` identical. Root `/openapi.json`, `/docs`, `/redoc` disappear → B5 mitigation required. Unknown route 404 changes from `{"detail"}` to envelope → B1. |
| V2  | Same spike, log output                                                                                                             | framework middleware does not populate the app's `request_context` contextvars → `correlation_id=None` in app log lines; bridge required in step 5.                                                                                                                                 |
| V3  | `papita agents init` on a disposable `git archive` export                                                                          | generates rules, skills, hooks, `agents.lock.json`; `verify` fails only on `.cursor/CLAUDE.md`; with `--adopt` → **`agent pack OK`**; Impeccable hook preserved in `hooks.json`.                                                                                                    |
| V4  | Framework dependency ranges vs installed backend packages                                                                          | all satisfied: fastapi 0.162.5, starlette 1.9.0, pydantic 2.14.3, pydantic-settings 2.16.2, sqlalchemy 2.1.8, alembic 1.20.1, psycopg 3.3.9, redis 8.1.0, hatchet-sdk 1.46.0, prometheus-client 0.26.0; `requires-python >=3.12` covers 3.14.                                       |
| V5  | RLS mechanism                                                                                                                      | framework `TenantSessionFactory` uses `SET LOCAL ROLE` + `set_config('app.tenant_id', …, true)` — the same as `set_tenant_rls_context()`.                                                                                                                                           |
| V6  | Body size                                                                                                                          | receipt PDFs and PO attachments allow 10 MiB (base64 ≈ 13.4 MiB) → framework default 1 MiB would break them; plan sets 16 MiB.                                                                                                                                                      |
| V7  | Helm                                                                                                                               | `papita-app-lib` lacks StatefulSet, initContainers, non-hook migration Job, ESO `v1beta1` → step 8 deferred (G2–G5).                                                                                                                                                                |
| V8  | Reusable CI                                                                                                                        | Python 3.14 + Poetry supported; Node quality is **pnpm-only** → D3 precedes the frontend job in `CI gate`.                                                                                                                                                                          |

### Framework gaps to raise upstream

- **G1** `papita doctor secrets` walks the filesystem and ignores `.gitignore`, so untracked
  local virtualenvs are reported. Proposal: honour `.gitignore` or skip `pyvenv.cfg` trees.
- **G2–G5** Helm library gaps listed in step 8.
- **G6** No release tag yet (D1).
- **G7** `reusable-python-quality` runs `interrogate -q <targets>` without `-c pyproject.toml`,
  so a root `[tool.interrogate]` exclude list is not applied (this repo: 73.5% vs 80.7%).
  Proposal: an `interrogate-config` input.
- **G8** The framework repository uses SHA-256 object ids. zizmor 1.33.1 (the version
  `reusable-actions-lint` installs) only accepts 40-character SHA-1 pins, so every consumer
  pinning a framework workflow to its real commit fails the framework's own actions lint; the
  examples use a 40-zero placeholder. Proposal: document a zizmor `unpinned-uses` policy for
  the framework or teach the lint about 64-character ids.
- **G9** `reusable-python-tests` cannot pass non-secret environment variables (this repo's
  tests need `JWT_SECRET_KEY`), so app test gates stay in the app workflow for now.
- **G10** The editor runs the managed guard hooks (`read-guard`, `shell-gate`, `mcp-gate`) with
  `failClosed: true` under the system `python3` (3.9 here). A hook file that does not load blocks
  every file read, shell command and MCP call; this happened during step 3. Proposal: a framework
  CI check that loads `papita_hooks.py` under Python 3.9, and a documented fallback when it fails.
- **G11** `papita agents verify` run from a framework source checkout prints "installed
  0.0.0+unknown" on every run (exit 0). Proposal: stamp the version into the source checkout.
- **G12** Poetry 2.2.1 (the local pipx build) cannot lock the framework's SHA-256 git dependency:
  it fails with an `objectformat` error and its content hash disagrees with CI. The dulwich git
  client also drops the connection on GitHub's protocol-v2 response. Poetry 2.4.3 with
  `POETRY_SYSTEM_GIT_CLIENT=true` locks it correctly. Proposal: pin Poetry in the framework docs
  and say which Poetry versions can lock SHA-256 pins.
- **G13** A request with a host outside `allowed_hosts` gets Starlette's plain-text `400 Invalid host
header`, not the error envelope. The status is right, but the body breaks the envelope rule. The
  app cannot fix this without copying framework middleware. Proposal: render the trusted-host
  rejection through the framework's error envelope.

## Decisions

| #   | Decision                                                                                                      | Status                                                                                                                                                                                                                                                                                    |
| --- | ------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | Framework pin                                                                                                 | **Decided:** cut framework `v0.1.0` first, pin every artifact to it (the tag itself is a separate, human-approved release in the framework repo)                                                                                                                                          |
| D2  | Version line                                                                                                  | **Decided:** align manifests with `papita versions`; cut this migration as a manual **`v2.0.0`** (automated releases stay capped at minor)                                                                                                                                                |
| D3  | Package manager / Node                                                                                        | **Decided:** pnpm, Node 22                                                                                                                                                                                                                                                                |
| D4  | Env var names                                                                                                 | **Applied in step 4:** today's names kept (recommendation); `PIGGIES_*` aliases not added                                                                                                                                                                                                 |
| D5  | Docs in prod                                                                                                  | **Step 5 applied the root-path part:** `/openapi.json`, `/docs` and `/redoc` are app-owned routes at the same paths. Gating them in production (session or off) is still open                                                                                                             |
| D6  | `{"detail"}` → envelope for non-domain errors                                                                 | **Decided:** adopt, documented as the breaking change                                                                                                                                                                                                                                     |
| D7  | Email in the in-app help search-syntax example (`by:<email>`)                                                 | **Decided:** keep, annotated `papita: allow-secret` as a reviewed exception                                                                                                                                                                                                               |
| D8  | Helm/release (step 8)                                                                                         | open — superseded by the Compose-on-Proxmox plan (`docs/migration/compose-pve-migration.md`, [#298](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/298)); Helm only if the app stays on `deploy_target=helm`, then defer until G2–G5 are fixed upstream                      |
| D9  | Issue prefix / domains for `.papita/project.toml`                                                             | **Decided:** prefix `PVT`, domains `api`, `web`, `workers`, `infra`, `docs`                                                                                                                                                                                                               |
| D10 | Real infra identifiers in `deploy/` and `.papita/helm.yaml` (private IPs, Cognito pool ids, tailnet hostname) | **Decided:** move them into GitOps-hub overlays / Secrets during step 8; left in place until then because they are live config                                                                                                                                                            |
| D11 | `require_secret` for `JWT_SECRET_KEY`                                                                         | **Decided:** keep the existing ≥32-character rule (`require_strong_secret`). The framework rejects placeholder prefixes (`test`, `secret`, ...), and CI and the test env use `test-jwt-secret-key-...`. Switching needs CI env changes in `.github/workflows/`, which need approval first |

## Implementation log

### Step 0 — feature-parity guard (done, uncommitted)

| File                                                                                 | What it guards                                                                                                                                               |
| ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `modules/backend/tests/architecture/test_route_surface.py` + `route_surface.v1.json` | 220 `(method, path)` pairs from OpenAPI may not disappear (additions pass); `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, `/redoc` must still be served |
| `modules/backend/tests/contracts/test_error_shapes.py` + `error_shapes.v1.json`      | all 98 registered domain exceptions keep status, `error_code`, `message`, `details`, `Retry-After` (checked over HTTP; `correlation_id` ignored)             |
| `modules/frontend/src/app/routeInventory.test.ts` + `routeInventory.snapshot.json`   | 57 pages/route handlers may not disappear; `/counts` → `/insights/balance` redirect stays                                                                    |

Mutation check: the error-shape test run against a `papita.web.create_app` build without the
app's handlers reports **98/98 drifted** entries, so the guard catches regressions.

### Step 1 — hygiene (done within approved scope, uncommitted)

- Docs: private IPs → `192.0.2.x`, tailnet hostname → `<tailnet>`, LAN/tailnet CIDRs →
  `<LAN CIDR>` / `<tailnet CIDR>`.
- Backend tests: AI endpoints → `192.0.2.105`; fixture emails → `example.com`.
- Frontend: e2e and screenshot-script emails → `example.com` domains.
- `cognito_admin.py` comment and `.env.example` comments: pool ids → `<region>_<pool-suffix>`.
- `.impeccable/critique/*.md`: absolute local paths → repo-relative.
- `utils/prod_bootstrap_<tenant>.py` → `utils/prod_bootstrap_tenant.py` with required
  `--slug`, `--name`, `--admin-email`; behaviour otherwise unchanged (random invite password,
  Cognito invite via outbox).
- `.gitignore`: `.env.*` with `!.env.example`. Added `.github/CODEOWNERS` and `SECURITY.md`.

- In-app help search-syntax example email: annotated as a reviewed exception (D7).

Remaining `doctor secrets` findings: live config in `deploy/` and `.papita/helm.yaml` (D10,
step 8), untracked `info/` venv and `.impeccable/hook.cache.json` (G1).
`doctor project`: 0 warnings; the 37 workflow errors are step 2a.

### Verification (2026-12-14)

| Check                                                                       | Result                                         |
| --------------------------------------------------------------------------- | ---------------------------------------------- |
| Backend no-Docker suites                                                    | **391 passed** (388 baseline + 3 parity tests) |
| Backend DB-backed suites (incl. edited `tests/api/test_admin_users_api.py`) | not run locally (no Docker) — must pass in CI  |
| Frontend unit                                                               | **79/79** (77 baseline + 2 inventory tests)    |
| Frontend typecheck / lint                                                   | pass / 0 errors, 23 warnings (unchanged)       |
| Playwright e2e (edited `login.spec.ts`)                                     | not run locally — CI                           |
| `ruff check` / `ruff format --check` on new and edited Python               | pass                                           |

### Step 2a — workflow pinning and permissions (committed `142e761`)

- Every third-party action in `.github/workflows/` and `.github/actions/setup-poetry/` is pinned
  to a commit SHA with a `# vX.Y.Z` comment. Each pin is the latest tag in the major version
  already in use (no major bumps), resolved with `git ls-remote --tags`.
- Top-level `permissions: contents: read` added to `codeql`, `frontend-quality`, `gitleaks`,
  `quality-control`, `supply-chain-check`, `trivy` and `unittests-python`; existing job-level
  blocks (`security-events: write` for CodeQL/Trivy) still apply.
- `papita-helm.yml`: `secrets: inherit` replaced with the three optional secrets that
  `reusable-helm.yml` declares; the reusable workflow is pinned to the hub's `main` SHA.
- CodeQL action comments corrected to the tag the existing SHA points at (`v4.39.5`).

`papita doctor project`: 37 errors → `project contract OK`. Pre-commit (actionlint, yamllint,
check-yaml, prettier) passes on the changed files.

### Step 2b — framework CI alongside (committed `b531e7e`; `agents-verify` added in step 3)

New `.github/workflows/ci.yml` (`CI`, pull requests + dispatch, `permissions: {}`) with one
`CI gate` job over:

| Job              | Source                                     | Notes                                                                      |
| ---------------- | ------------------------------------------ | -------------------------------------------------------------------------- |
| `secret-scan`    | framework `reusable-secret-scan`           | gitleaks on the PR range; `papita-doctor: false` until step 8 (D10)        |
| `actions-lint`   | framework `reusable-actions-lint`          | actionlint + zizmor                                                        |
| `python-quality` | framework `reusable-python-quality`        | ruff, ruff format, mypy (config packages); `interrogate: false` (G7)       |
| `helm-check`     | framework `reusable-helm-check`            | strict lint + kubeconform for `values.yaml` and the five overlay sets      |
| `backend-tests`  | `unittests-python.yml` via `workflow_call` | coverage gate, OpenAPI contract, atomicity, full suite (no Codecov upload) |
| `quality`        | `quality-control.yml` via `workflow_call`  | pre-commit                                                                 |
| `frontend`       | `frontend-quality.yml` via `workflow_call` | lint, typecheck, unit, build, Playwright smoke (npm until D3)              |
| `branch-sync`    | `branch-sync.yml` via `workflow_call`      | not behind `main`                                                          |

- Framework workflows are pinned to framework `main` (`e6228d0…`, 64-character SHA-256 id) until
  `v0.1.0` exists (D1); zizmor `unpinned-uses` is suppressed on those lines (G8).
- The four called workflows gained `workflow_call`; their concurrency groups include
  `github.workflow`, so a standalone run and the `CI` call never cancel each other.
- zizmor clean-up so `actions-lint` passes: `persist-credentials: false` on checkouts that never
  push or fetch; reasoned ignores where credentials are used (`release.yml` tag push,
  `argo-prod-deploy.yml` GitOps push, `branch-sync.yml` fetch of `main`); `packages: write`
  moved from the top level to the image publish job; `setup-poetry` reads `with-groups` from
  `env:`; the GitOps App token's blanket scope is suppressed (narrowing it is untested on prod).
- **Not in `CI` yet:** `bash-security`, `checkov` and `supply-chain-check` (path-filtered today;
  calling them would either run them on every PR or skip them, and `release.yml` treats a
  skipped check run as a failure), framework `trivy` (its SARIF upload job is skipped when
  upload is off), `reusable-python-tests` (G9) and `reusable-node-quality` (pnpm, D3).
- Local verification: the four framework jobs' commands were replayed locally and pass; gitleaks
  on the PR range and the last 40 commits finds nothing. A full-history scan (what a dispatched
  run does) reports 38 `generic-api-key` matches, all `idempotency_key="…"` literals in API
  tests (false positives; PR runs are unaffected).

`actionlint`, `zizmor --offline --min-severity=medium` (no findings), `papita doctor project`
(`project contract OK`) and pre-commit on the changed files all pass. The workflows have not
run on GitHub yet; the first PR is the real check.

### Step 3 — agent layer (done, uncommitted on `chore/papita-adoption-step3-agents`)

- `papita agents init --root . --adopt` run. Framework-managed files: `.cursor/rules/papita/**`,
  framework skills under `.cursor/skills/`, `.cursor/hooks/papita_hooks.py`, `.cursor/CLAUDE.md`,
  root `CLAUDE.md`, `AGENTS.md` (symlink to `.cursor/AGENTS.md`), `.claude/**`, `agents.lock.json`.
  The `.cursor/hooks.json` and `.codex/hooks.json` entries are merged; the Impeccable hook is kept.
- Project-owned and kept: `.cursor/AGENTS.md`, the Impeccable pack, `.agents/` symlinks.
  `.cursor/rules/receipt-parser-changes.mdc` moved to `.cursor/rules/project/`.
- `.papita/project.toml`: harnesses `cursor`, `claude`, `codex`; issue prefix `PVT`, domains
  `api`, `web`, `workers`, `infra`, `docs` (D9); `extra_components` left empty until steps 4–7
  import `papita.*`.
- `.pre-commit-config.yaml`: framework-managed paths are excluded only from the hooks that rewrite
  them (`ruff`, `ruff-format`, `prettier`, `markdownlint`) and, for the guard hook file alone, from
  `pylint` and `detect-private-key` (its pattern table contains private-key marker literals).
  Without the ruff exclude, the py314 target rewrote the guard hook into syntax the system
  `python3` rejects. Secret scanning and the other checks still run on managed files;
  `papita agents verify` checks their hashes.
- `ci.yml`: new `agents-verify` job (framework checkout at `e6228d0`, runs
  `python3 -P -m papita.cli.main agents verify --root .`), listed in `CI gate`.

Verification: `papita agents verify --root .` → `agent pack OK`; `actionlint`, zizmor (no
findings), `papita doctor project` (`project contract OK`), pre-commit on the changed files.
The job's Python version (3.12 on `ubuntu-24.04`) was not exercised locally; the first CI run
is the check.

### Step 4 — backend core (done, committed locally on `chore/papita-adoption-step4-backend`, stacked on step 3; not pushed)

- Dependency: `papita-platform` core only, pinned to `e6228d0…` (the commit CI uses). The extras
  (`fastapi`, `metrics`, `sqlalchemy`, `postgres`, `redis`, `hatchet`) wait for steps 5–6 because
  nothing imports them yet. Root `poetry.lock` regenerated with Poetry 2.4.3
  (`POETRY_SYSTEM_GIT_CLIENT=true uvx --from 'poetry==2.4.3' poetry lock`, see G12).
- `modules/backend/Dockerfile`: git is installed only for the `pip install .` layer and purged in
  the same `RUN`, so the runtime image does not keep it.
- `Settings` extends `PlatformSettings` with `env_prefix=""`, so every env name is unchanged (D4).
  The env file is still loaded, as today (the framework default is off). Secrets are `SecretStr`:
  `jwt_secret_key`, `cognito_admin_secret_access_key`, `google_oauth_client_secret`,
  `github_oauth_client_secret`, `cognito_app_client_secret`. Seven call sites use `.get_secret_value()`.
- Secret validation keeps the existing rule (≥32 characters) through `require_strong_secret`
  instead of `require_secret` (D11).
- `presentation/api/errors.py` rewritten around one table, `_ERROR_SPECS`, generated from the
  committed handlers (98 entries). One handler renders every table entry. Fallbacks cover FastAPI
  `HTTPException` (`_HTTP_ERROR_CODES`, with the reason phrase when there is no detail),
  `RequestValidationError` (422 `VALIDATION_ERROR`, input values dropped), and unhandled exceptions
  (500 `INTERNAL_ERROR`, generic message, no internals). The table keeps the per-type metric side
  effects (`METRIC_STALE_APPROVAL`, `METRIC_LOCK_CONSISTENCY_FAILURE`, found by auditing every handler
  body). The app keeps its own table instead of the framework `ErrorRegistry` so those side effects
  stay explicit in one place. The envelope is built with `papita.core.errors.error_body`.
  `correlation_id` comes from request state and is also sent as `X-Correlation-ID` on error responses,
  which covers unhandled 500s.
- Logging: `configure_service_logging(settings)` in `infrastructure/observability/logging_filter.py`,
  called from `create_app`. It calls the framework `configure_logging` (JSON, level and service from
  settings) and attaches the app's `SecretRedactingFilter` and `CorrelationContextFilter` to the root
  handlers, so records propagated from child loggers are covered too. This replaces the logger-level
  install helpers. Smoke check: `jwt_secret_key=`, `code_verifier=` and a `vpt_` token logged through a
  child logger came out masked in the JSON line.
- Tests:
  - `tests/auth/test_jwt_token_service.py`: `.get_secret_value()` at the two `pyjwt.encode` calls.
  - `tests/auth/test_auth_api.py::test_token_rejects_bad_password`: compares every field except
    `correlation_id`. The envelope now carries a per-request id by design. The anti-enumeration
    check (same `error_code`, `message`, `details` for a wrong password and an unknown account) is
    unchanged.
  - New `tests/contracts/test_error_envelope.py` (3 tests): unknown route 404, validation 422 that
    does not echo input, unhandled 500 with no internals. Each checks that `correlation_id` equals
    `X-Correlation-ID`.
- Verification (2026-12-14):
  - `pytest modules/backend/tests`: 522 passed (519 baseline + 3 new), warnings unchanged.
  - Parity guards (`tests/contracts`, `tests/architecture`) pass with the committed snapshots; none regenerated.
  - `pre-commit run --files` on the changed files: every hook passed (ruff, ruff-format, mypy,
    pylint 10.00, interrogate, OpenAPI snapshot, hadolint).
  - `uvx --from 'poetry==2.4.3' poetry check --lock`: exit 0.
  - **Not verified:** `docker build` of `modules/backend/Dockerfile`. The build container cannot reach
    `pypi.org` (a clean `python:3.14-slim` container times out on `hatchling`, while the host reaches
    it). The git layer installs fine. Rebuild from a machine with network access before merging.
- Behaviour changes: B1 (non-domain errors use the envelope), B2 (`correlation_id`) and B9 (JSON logs).
- Decided by the owner: D11 kept (≥32-character rule); B9 kept (JSON logs by default).
- Open: `uv.lock` and `modules/backend/poetry.lock` are stale and unused by CI (root `poetry.lock`
  is authoritative), so they are a cleanup candidate; the hook flags `test_auth_api.py` fixture
  passwords as credentials (pre-existing lines, not added here).

### Step 5 — web layer (done locally, uncommitted; on top of the step 4 branch)

- The app is built by the framework factory `papita.web.create_app`. The 35 domain routers are passed
  individually in their original order and mounted under `/api` by the framework (`api_prefix`).
  `metrics="off"`, title and version unchanged. The factory has no `description` argument, so
  `app.description` is set after creation.
- Deviation: the app's domain error table stays in `errors.py` and is registered after the factory
  (the framework `ErrorRegistry` cannot carry per-type details, metric side effects or reason logging).
  Our handlers for `HTTPException` and `RequestValidationError` replace the framework's. The unhandled
  `Exception` handler is removed: the framework's catch-all runs inside its correlation middleware and
  renders the envelope itself (`INTERNAL_ERROR`, "An unexpected error occurred.", B12).
- Correlation: `correlation_middleware.py` is deleted. `request_context.py` reads and writes the
  framework context variables (`papita.core.context`), so log lines, the idempotency gate and the
  response header come from one source. The id is now the framework's 32-character hex value (B6).
- Health: `/health/live` and `/health/ready` are the framework's routes. PostgreSQL (`SELECT 1`) is a
  check in a `HealthRegistry`; Redis is added only when the session store enforces it. The `/health`
  summary (public plus bearer SLI view) stays an app route. FastAPI 0.165 wraps included routers, and
  the framework hides its probe routes from the schema, so `_expose_probes_in_schema` clears that flag
  on the probe children. Without it, `/health/live` and `/health/ready` would drop out of the OpenAPI
  contract (the route-surface guard caught this).
- Docs: `/openapi.json`, `/docs`, `/docs/oauth2-redirect` and `/redoc` are app-owned routes at the same
  paths as before. `/api/docs` is off (`docs_enabled` defaults to false, and stays off).
- Headers and limits come from the framework: security headers on every response (CSP
  `default-src 'none'` and `Cache-Control: no-store` on `/api` only), body limit 16 MiB (B11), trusted
  host outside local and CI. No overlay sets `ENVIRONMENT`, so deploys are not affected now. A hardened
  environment must set `ALLOWED_HOSTS` or it will not boot (B4 stays open for step 8). Note that
  `Cross-Origin-Resource-Policy: same-origin` is also set on every response (framework default); the
  workbench is same-origin through the BFF, so no change is expected, but check downloads in preprod.
- Dependency: `papita-platform[fastapi]` at the same pin. Lock regenerated with Poetry 2.4.3
  (`POETRY_SYSTEM_GIT_CLIENT=true uvx --from 'poetry==2.4.3' poetry lock`); `poetry check --lock` exit 0.
- Tests:
  - `test_cursor_pagination_and_health.py`: readiness assertions use the platform body (B10).
  - `test_error_envelope.py`: unhandled 500 message is the platform text (B12).
  - `tests/contracts/openapi.v1.json` regenerated after a semantic review. Only the `/health/live` and
    `/health/ready` entries changed (summary, operationId, readiness response schema). No path or
    component changed. Route inventory unchanged (no route removed).
  - New `tests/contracts/test_platform_web_surface.py` (6 tests): security headers on `/api` and their
    absence on probes; 413 envelope over the limit; `/metrics` not served; root docs served and
    `/api/docs` absent; readiness returns 503 with no error detail.
- Verification (2026-12-14):
  - `pytest modules/backend/tests` (no Docker, `JWT_SECRET_KEY` set): 528 passed (522 + 6 new).
  - `pre-commit run --files` on the changed files: every applicable hook passed (ruff, ruff-format,
    mypy, pylint, interrogate, OpenAPI snapshot, prettier, detect-private-key).
  - `uvx --from 'poetry==2.4.3' poetry check --lock`: exit 0.
  - **Not run:** `docker build` (per owner instruction; follow-up). **Not run:** preprod checklist
    (login for every provider, receipt PDF upload, PO attachment, insights, downloads). It needs a
    preprod deploy, so it stays pending before this step is merged.

### B4 — trusted-host enforcement (code done; overlay values set, cluster sync gated)

- Framework behaviour (`papita.web.create_app`): the host check is active outside `local` and `ci`.
  `preprod` and `prod` need a non-empty `allowed_hosts` with no wildcard, or the app refuses to
  boot. `/health` paths bypass the check, because kubelet sends the pod IP as `Host`.
- Code (this step): `ALLOWED_HOSTS` accepts a JSON list or a comma-separated string (`NoDecode` and
  a parser in `Settings`). Before, a comma-separated value raised a raw `SettingsError` traceback.
  The example env file documents both variables (commented out, so local runs are unchanged).
  Tests: six in `tests/contracts/test_platform_web_surface.py` (refuses to boot, both formats,
  listed host accepted, unlisted host rejected, probes bypass, local does not check hosts).
- Which `Host` values reach the backend (checked in the chart and the code):
  - The frontend BFF calls `http://piggies-vetpharma-backend:8000` (`frontend.apiOrigin`), so the
    Host is the in-cluster Service name.
  - The smoke job calls `/openapi.json` on that same Service name.
  - The legacy `post-helm-smoke.sh` calls `127.0.0.1`.
  - The ingress routes only to the frontend, and no frontend source forwards the browser's Host to
    the backend. So the list is the Service name plus `127.0.0.1`. Public ingress hosts are **not**
    needed. The earlier plan ("ingress hosts in every overlay") was wrong and is corrected here.
- Overlay change, under `backend.env`: `ENVIRONMENT` and `ALLOWED_HOSTS: '["piggies-vetpharma-backend","127.0.0.1"]'`.
  - `values.preprod.yaml`: **applied** (commit `91c5396`, approved). The next preprod deploy runs hardened.
  - `values.public.yaml` (prod): **values set** on PR #311. Cluster sync still needs a separate deploy approval.
  - `values.lab.yaml`: unchanged, by decision. The lab is LAN-only and stays unhardened.
- Effect at deploy time: overlays take effect only after the matching environment is synced. Lab stays unhardened.
- Not verified: `helm template` with the proposed overlays, and a preprod deploy (human-run).
- Framework gap G13 (plain-text 400 body) is open; no local workaround.

### PVT-004 — workers and Hatchet orchestration (`papita.jobs`)

- Dependency: enabled `hatchet` extra on `papita-platform[fastapi,sqlalchemy,auth,redis,hatchet]` at
  `v0.2.0` (locks `hatchet-sdk 2.1.1`), bumped `.github/workflows/ci.yml` and `modules/frontend/package.json`
  (`@papita/*`) to `v0.2.0`, and synced the `jobs` agent-pack rules/references via `papita agents sync`.
- Facade (`infrastructure/orchestrator/adapter.py`): `build_hatchet_settings()` reads
  `PAPITA_HATCHET_*` first and falls back to `HATCHET_CLIENT_*` (auto-enabling
  `allow_cluster_plaintext=True` only when `tls_strategy="none"` and `host_port` is
  `*.svc` / `*.svc.cluster.local`), keeping existing Helm secrets and Compose envs working while
  enforcing all `HatchetSettings` TLS/host invariants.
- Tasks & workers: `receipt-extract`, `receipt-extract-reconcile`, `insights-async-job`,
  `lot-expiry-scan`, `vfd-expiry-scan`, `reorder-policy-eval`, `outbox-relay`, and
  `stock-projector` register through `HatchetAdapter.task(...)`. Tenant-scoped inputs subclass
  `TenantJobInput` with `tenant_concurrency(...)` and non-retryable `InvalidJobInputError`
  (no input values leaked). Legacy CLI pollers (`infrastructure/workers/cli.py`) run on
  `papita.jobs.PollingWorker` and `run_outbox_relay` (`MultiTenantOutboxRelay`), keeping the
  existing `outbox_event` table schema intact.
- Metrics scrape posture (Compose-on-Proxmox vs Helm):
  - `presentation/api/app.py` keeps `metrics="off"` on `papita.web.create_app(...)`; the
    authenticated `/health` endpoint continues exposing app-level SLI snapshots (`outbox_lag_seconds_max`,
    etc.).
  - Under **Compose-on-Proxmox** (#298), Prometheus scrapes host/container exporters on the internal
    bridge network without requiring a Kubernetes `ServiceMonitor` or `papita-app-lib`. Only enable
    `papita.web` `/metrics` (`metrics="internal"` on a dedicated internal port, e.g. `:9100`) if a
    Prometheus scrape target is explicitly added for the API/worker containers; never expose `/metrics`
    on the public ingress or BFF proxy.
  - Under **Helm**, `/metrics` remains off until `deploy_target=helm` adopts `papita-app-lib`
    (step 8, deferred).
