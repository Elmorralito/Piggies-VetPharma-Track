# Papita adoption — pending backlog

Ordered for follow-up after #308–#311. Gates marked **human approval** must wait for an
explicit yes in chat (guardrails).

## Done (do not re-open unless pin/regressions)

| #297 item             | Outcome                                                    |
| --------------------- | ---------------------------------------------------------- |
| 1 Pin bump            | App on **`v0.2.0`** (#308 → #310)                          |
| 3–5 Step 6 + layering | #308; layer import exemptions cleared (feedback repo port) |
| 7–11 Frontend track   | #309 + #311; remaining shims listed below                  |
| 12 Redis rate limits  | #308                                                       |
| 14 Jobs               | #310 (`papita.jobs`)                                       |

## Still open

### A. Prod B4 overlay — **done in values** (await cluster sync)

|        |                                                                                                                  |
| ------ | ---------------------------------------------------------------------------------------------------------------- |
| Scope  | `values.public.yaml` sets `ENVIRONMENT: "prod"` and `ALLOWED_HOSTS: '["piggies-vetpharma-backend","127.0.0.1"]'` |
| Gate   | Values change approved; **do not** `helm upgrade` / Argo sync without a separate deploy approval                 |
| Verify | After sync: API boots; BFF and smoke Job Host headers still use the Service name                                 |

### B. Deep `papita.auth` (JWT / Cognito / OAuth / session store)

Facades only; keep Cognito JWKS, Hosted UI, OAuth, owned HS256 claims, and Redis session
semantics. Highest regression risk — track under `papita-unified-auth`, not a drive-by.

### C. Idempotency / outbox **table** swaps

App `idempotency_record` / `outbox_event` schemas differ from framework tables. **Decision: keep
the app stores (option A).** They already meet the platform contracts (tenant FK, RLS,
same-transaction outbox), and the framework tables would widen idempotency scope to principal and
route. Any future swap follows [`papita-idempotency-outbox-swap-plan.md`](papita-idempotency-outbox-swap-plan.md)
and needs **human approval** for the shared DB.

### D. Metrics / step 8

`/metrics` stays off on the public API. Helm/`papita-app-lib` deferred — Compose-on-Proxmox ([#298](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/298)) supersedes chart port; Step 8 / D8 wording is on `main` ([#297](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/297)).
Epic #304 close-out: cut **`v2.0.0`** with `papita release prepare` after a breaking Conventional Commit (the GitHub Semantic Release workflow caps majors at minor). Do not hand-edit version fields.

### E. Incremental frontend shims (not epic blockers)

These leftovers are recorded so the next agent does not treat them as unfinished 7a/7b work:

- Local [`FormField`](../../modules/frontend/src/components/FormField.tsx) keeps label text and `?` help; do not swap to `@papita/ui` `FormField` until that UX survives.
- [`src/lib/types.ts`](../../modules/frontend/src/lib/types.ts) still aliases generated OpenAPI schemas; typegen `--check` already gates drift.
- Insights admin / saved-view writes still use `withIdempotency`; other pages use `idempotentMutation`. Both reuse one key per submit.
- `newIdempotencyKey()` remains exported from `src/lib/api.ts` with no app callers.

## Explicit non-goals (until decided)

- Rewriting domain or application business rules
- Carrier integrations / ML forecasting
- Vendoring patches of `papita-app-lib` to force step 8
