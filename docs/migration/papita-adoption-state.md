# Papita adoption — current state (handoff SSOT)

Last verified: **2026-12-21** against `main` (through [#297](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/297)).
Strategy / decisions: [papita-framework-adoption.md](./papita-framework-adoption.md).
Pending backlog: [papita-adoption-pending.md](./papita-adoption-pending.md).

## One-line status

**Backend steps 0–6 + redis rate limits + password/`api_tokens` parity + `papita.jobs` are on `main`.**
**Frontend `@papita/*` + BFF/client/CSP/typegen + operational `web-data` pages are on `main` (#309, #311).**
**Prod B4 overlay values are set; cluster sync stays a separate deploy gate.**
**Epic close-out:** child issues #305–#307 are closed; cut SemVer **`v2.0.0`** with `papita release` (automated workflow caps majors at minor).
**Still deferred:** Cognito/OAuth/`TokenService` deep auth swap, idempotency/outbox **table** swaps, Helm/`papita-app-lib` (step 8; superseded by Compose-on-Proxmox per #297 / #298).

## Framework pin

| Artifact                                                        | Pin                                                                         |
| --------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `modules/backend/pyproject.toml`                                | `papita-platform[fastapi,sqlalchemy,auth,redis,hatchet]` @ tag **`v0.2.0`** |
| Root `poetry.lock`                                              | Same                                                                        |
| `.github/workflows/ci.yml` reusable workflows + `agents-verify` | `v0.2.0` SHA                                                                |
| Frontend `@papita/*`                                            | `v0.2.0`                                                                    |

## Step status vs git

| Step                        | Plan title                             | Status                       | Evidence                                                                                    |
| --------------------------- | -------------------------------------- | ---------------------------- | ------------------------------------------------------------------------------------------- |
| 0–5                         | Parity, hygiene, CI, agents, core, web | **Done**                     | #290–#296                                                                                   |
| 6a                          | Architecture asserts                   | **Done**                     | #308 — `assert_rls_coverage`, layer imports (0 exemptions)                                  |
| 6b                          | Tenant RLS binding                     | **Done**                     | #308 — `bind_tenant` behind `set_tenant_rls_context`                                        |
| B4 overlays                 | Trusted host                           | **Done in values**           | Preprod + prod set `ENVIRONMENT` + `ALLOWED_HOSTS` (cluster sync is a separate deploy gate) |
| Redis rate limits           | Shared limiter                         | **Done**                     | #308 — `SlidingWindowRateLimiter`                                                           |
| Auth passwords              | Argon2 facade                          | **Done**                     | #308 — `papita.auth.passwords`                                                              |
| Auth deep                   | JWT / Cognito / OAuth / `vpt_` store   | **Deferred**                 | Keep app adapters; domain `api_access_token` stays papita-free                              |
| Idempotency / outbox tables | Schema swap                            | **Deferred**                 | App tables kept; schema differs from framework                                              |
| Jobs                        | `papita.jobs`                          | **Done**                     | #310                                                                                        |
| Frontend 7a–7b + web-data   | BFF, client, CSP, queries              | **Done with recorded shims** | #309 + #311; local `FormField`, `types.ts` aliases, mixed idempotency helpers               |
| 8                           | Helm / `papita-app-lib`                | **Deferred**                 | G2–G5 / #298                                                                                |

## Backend — what already uses Papita

| Area                         | Path / note                                                                                                         |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Settings / logging / context | `infrastructure/config`, `observability/*`                                                                          |
| Web factory                  | `presentation/api/app.py` (`create_app`, health)                                                                    |
| Tenancy                      | `persistence/session.py` → `papita.data.tenancy.bind_tenant`                                                        |
| Redis rate limit             | `presentation/api/auth_rate_limit.py`                                                                               |
| Passwords                    | `infrastructure/auth/argon2_password_hasher.py`                                                                     |
| Jobs                         | `infrastructure/orchestrator/*`, `workers/cli.py`                                                                   |
| Tests                        | `test_papita_rls_coverage`, `test_papita_layer_imports`, `test_papita_adoption_parity`, `test_papita_jobs_adoption` |

## Intentional keepers

- App SQLAlchemy `Base` + Alembic history
- App `idempotency_record` / `outbox_event` tables and stores
- Cognito / OAuth / owned HS256 JWT / `vpt_` personal tokens (format parity with `papita.auth.api_tokens` only)
- Helm chart ownership until step 8
- `/metrics` stays `off` on the public API
- Local `FormField` (label + `?` help) instead of `@papita/ui` `FormField`
- Incremental `src/lib/types.ts` `ApiSchema<...>` aliases
- Some Insights writes still call `withIdempotency` rather than `idempotentMutation`

## Where to continue

1. **Auth deep** — only behind `papita-unified-auth` / dedicated issue; existing auth tests are the gate.
2. **Table swaps** — only with a migration plan and human approval.
3. Prod B4 values are set; apply only with a separate deploy / Argo sync approval.
4. Compose-on-Proxmox deploy track ([#298](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/298)) replaces step-8 Helm unless `deploy_target` stays `helm`.
