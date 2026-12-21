# Papita adoption — test plan

Run the smallest suite that proves the step; do not claim results you did not run.
Repo Poetry env (`.venv`, in-project) is the default interpreter. Frontend uses pnpm.

## Always green (parity — every migration PR)

```bash
# Backend no-Docker subset (parity + domain/unit/architecture/contracts)
.venv/bin/pytest --no-cov \
  modules/backend/tests/domain \
  modules/backend/tests/unit \
  modules/backend/tests/architecture \
  modules/backend/tests/contracts \
  modules/backend/tests/test_package.py \
  modules/backend/tests/auth/test_papita_adoption_parity.py

# Frontend
cd modules/frontend && pnpm run typecheck && pnpm run lint && pnpm run test:unit
```

Must keep snapshots honest:

- `modules/backend/tests/architecture/route_surface.v1.json`
- `modules/backend/tests/contracts/error_shapes.v1.json`
- `modules/backend/tests/contracts/openapi.v1.json`
- `modules/frontend/src/app/routeInventory.snapshot.json`

Update a snapshot only with an intentional contract change noted in the PR.

Local `.env` can make this subset fail (Hatchet TLS / Redis readiness) even when CI is green.
Treat CI `unittests-python` as the authoritative no-Docker result when the working tree loads `.env`.

## After pin bump (`v0.2.0`)

```bash
POETRY_SYSTEM_GIT_CLIENT=true uvx --from 'poetry==2.4.3' poetry lock   # if lock regen needed
uvx --from 'poetry==2.4.3' poetry check --lock
poetry install --with dev
papita agents verify --root .   # or PYTHONPATH=.papita-framework/... as CI does
.venv/bin/pytest --no-cov modules/backend/tests/contracts/test_platform_web_surface.py
cd modules/frontend && pnpm run typegen:check
```

CI: full `CI` workflow / `CI gate` must pass (includes reusable framework jobs).

## Step 6a / 6b (data + asserts)

```bash
.venv/bin/pytest --no-cov modules/backend/tests/architecture

# RLS / persistence / atomicity — needs Docker (testcontainers)
.venv/bin/pytest modules/backend/tests/persistence/test_rls_tenant_isolation.py \
  modules/backend/tests/integration/atomicity/test_rls.py
```

Confirm app still sets role `piggies_app` and GUC `app.tenant_id` through `bind_tenant`.

## Frontend step 7a (BFF + client)

```bash
cd modules/frontend
pnpm run typecheck && pnpm run lint && pnpm run test:unit
pnpm run test:e2e   # especially login, receipt intake PDF, downloads, insights
```

Manual / e2e focus:

- Unsafe mutations still send a stable client Idempotency-Key
- Proxy status codes (201/204) and binary/`Content-Disposition` downloads
- Cookie clear on session-ending upstream codes
- No JWT written to `localStorage` / `sessionStorage`

## Frontend step 7b (CSP)

Full Playwright pass over inventory routes before flipping CSP.
If nonce CSP breaks `/docs` or a page, keep static CSP and document the failure.

## Preprod checklist (step 5 / B4 — still pending as functional proof)

Human-run after deploy (not automatable here without approval):

- [ ] Login: local password, Cognito, Google/GitHub OAuth as enabled
- [ ] Tenant select
- [ ] Receipt PDF upload (~base64 near body limit)
- [ ] PO attachment upload
- [ ] Insights + async jobs
- [ ] Tabular / blob downloads
- [ ] Hardened host: wrong `Host` rejected with envelope; probes still 200
- [ ] Smoke job against in-cluster Service DNS

## Prod B4

- [ ] `helm template` (or chart render) with proposed `values.public.yaml`
- [ ] Deploy only after preprod checklist green + explicit approval
- [ ] Rollback: remove `ENVIRONMENT`/`ALLOWED_HOSTS` or restore previous overlay

## Step 8 / release

Deferred. When started: `papita versions check`, chart render for all overlays, smoke PostSync, no silent `secrets: inherit`.
Epic #304 close-out is SemVer `2.0.0` via `papita release` after human approval.

## Historical local baselines (do not treat as current without re-run)

Recorded in the strategy implementation log around 2026-12-14:

- Backend no-Docker: ~528 passed after step 5
- Frontend unit: ~79 passed
- Docker build of backend image: **not verified** in that log
- Preprod functional checklist: **not run** in that log

Re-run and quote fresh numbers in any PR that claims green.
