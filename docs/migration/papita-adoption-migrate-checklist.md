# Papita adoption — migrate checklist (today → framework)

Compatibility-first: replace plumbing behind stable facades; delete local code only after parity tests pass.
Product rules (no JWT in `localStorage`, no auto VFD / replenishment approval) stay.

Living status: [papita-adoption-state.md](./papita-adoption-state.md). Pin is **`v0.2.0`**.

## Backend

| Today                            | Keep / migrate                    | Framework target                                                            | Notes                                                           |
| -------------------------------- | --------------------------------- | --------------------------------------------------------------------------- | --------------------------------------------------------------- |
| `Settings` + `PlatformSettings`  | **Done**                          | `papita.core` settings                                                      | `env_prefix=""` (D4); JWT ≥32 via `require_strong_secret` (D11) |
| `errors.py` + `_ERROR_SPECS`     | **Keep table**                    | `error_body` already; optional later `ErrorRegistry`                        | Metric side effects stay in app table                           |
| Logging filters                  | **Done bridge**                   | `configure_logging`                                                         | Keep app redaction until proven equivalent                      |
| `request_context`                | **Done**                          | `papita.core.context`                                                       |                                                                 |
| Custom `create_app`              | **Done**                          | `papita.web.create_app`                                                     | App routes for `/health` summary + root docs                    |
| `set_tenant_rls_context`         | **Done (6b)**                     | `bind_tenant` with `app_role="piggies_app"`, `setting_name="app.tenant_id"` | Same GUC/role; `TenantSessionFactory` is unused                 |
| Hand `CREATE POLICY`             | **Migrate (future migrations)**   | `enable_tenant_rls`                                                         | Do not rewrite history                                          |
| Sample RLS tests                 | **Done**                          | `assert_rls_coverage`                                                       |                                                                 |
| `IdempotencyGate` / SQL store    | **Keep app table**                | `IdempotencyKey` + app `idempotency_record`                                 | Option A: do not swap schema                                    |
| `test_idempotency_gate_required` | **Done**                          | route-policy / `IdempotencyKey`                                             | Allowlist exists today                                          |
| `test_domain_purity`             | **Done**                          | `assert_layer_imports`                                                      | 0 exemptions after receipt AI feedback port                     |
| App `Base` / UoW / engine        | **Keep**                          | Optional `build_engine` later                                               | No constraint rename                                            |
| Alembic env hand roles           | **Optional later**                | `create_app_role` / `grant` / `make_append_only`                            |                                                                 |
| Outbox table + relay             | **Keep tables; jobs facade done** | `papita.jobs` relay helpers                                                 | App `outbox_event` schema kept                                  |
| Redis session store              | **Deferred**                      | `papita.redis.sessions`                                                     | Keep current Redis session semantics                            |
| In-memory auth/AI throttles      | **Done**                          | `papita.redis` rate limit                                                   | Hardened envs require `REDIS_URL`                               |
| JWT / Cognito / OAuth / `vpt_`   | **Keep for now**                  | `papita.auth`                                                               | Passwords/`api_tokens` parity done; deep swap deferred          |
| Cursor pagination                | **Optional**                      | `papita.core.pagination`                                                    | App opaque cursors work                                         |
| Metrics `/health` SLI            | **Keep until step 8**             | framework `/metrics`                                                        | `metrics="off"` today                                           |
| Hatchet orchestrator             | **Done**                          | `papita.jobs.hatchet`                                                       | #310                                                            |

## Frontend

| Today                             | Keep / migrate        | Framework target                                                          | Notes                                                         |
| --------------------------------- | --------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------- |
| npm + lockfile                    | **Done (D3)**         | pnpm + Node 22                                                            | #309                                                          |
| No `@papita` deps                 | **Done**              | `@papita/web-core`, `@papita/next-bff`, `@papita/ui`, `web-data`, typegen | Pin `v0.2.0`                                                  |
| `src/lib/api.ts`                  | **Done facade**       | `createApiClient` / `ApiError`                                            | Keep dedupe, 5s cache, `LOCAL_RATE_LIMITED`                   |
| `api/proxy/[...path]`             | **Done**              | `createBffProxy`                                                          | Status/binary passthrough; `allowPrefixes`                    |
| `backend.ts` auto Idempotency-Key | **Done**              | Client must send key on unsafe methods                                    | Framework does not mint server-side                           |
| Origin / redirect helpers         | **Done**              | `isTrustedSameOrigin`, `safeRedirectPath`                                 |                                                               |
| `vp_session` cookie               | **Keep name**         | `setSessionCookie` / `__Host-` later                                      | `__Host-` is a logout event                                   |
| `middleware.ts`                   | **Done**              | Next 16 `proxy.ts` + `createAuthProxy`                                    | Pair with CSP                                                 |
| Static CSP unsafe-\*              | **Done (7b)**         | nonce + `strict-dynamic`                                                  | Playwright gate passed in #309 CI                             |
| Hand `types.ts`                   | **Partial**           | `papita-typegen` + `ApiSchema<...>` aliases                               | Incremental leftovers remain                                  |
| `.vp-*` + DESIGN.md               | **Partial**           | `--papita-*` + `@papita/ui`                                               | Dialog / ErrorPanel / notices wrapped; local `FormField` shim |
| `useEffect` + apiFetch            | **Done page-by-page** | `@papita/web-data` + query keys                                           | Remaining writes may still use `withIdempotency`              |
| Cognito/OAuth route handlers      | **Keep in 7a**        | sealedCookie / pkce later                                                 |                                                               |
| Table prefs localStorage keys     | **Preserve keys**     | `useTablePreferences`                                                     | Avoid user data loss                                          |

## Deploy / CI / release

| Today                                     | Keep / migrate     | Framework target                    | Notes                            |
| ----------------------------------------- | ------------------ | ----------------------------------- | -------------------------------- |
| App Helm chart                            | **Keep**           | `papita-app-lib`                    | Blocked G2–G5                    |
| `argo-prod-deploy.yml` / semantic-release | **Keep**           | `papita release` / deploy workflows | D2 / D8 / step 8                 |
| Framework reusable CI jobs                | **Done**           | Expand when pnpm / extras ready     | Pin `v0.2.0`                     |
| Preprod + prod `ALLOWED_HOSTS`            | **Done in values** | Cluster sync gated                  | B4                               |
| Live identifiers in deploy overlays       | **D10**            | Move in step 8                      | Do not scrub live GitOps blindly |

## Decisions already locked (do not re-open casually)

See strategy doc table D1–D11. Especially: D1 tag pin, D3 pnpm/Node 22, D4 unprefixed env, D9 `PVT`, D11 JWT length rule, D8 Helm defer.
