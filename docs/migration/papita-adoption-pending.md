# Papita adoption — pending backlog

Ordered for follow-up after #308–#311. Gates marked **human approval** must wait for an
explicit yes in chat (guardrails).

## Done (do not re-open unless pin/regressions)

| #297 item             | Outcome                                                    |
| --------------------- | ---------------------------------------------------------- |
| 1 Pin bump            | App on **`v0.2.0`** (#308 → #310)                          |
| 3–5 Step 6 + layering | #308; layer import exemptions cleared (feedback repo port) |
| 7–11 Frontend track   | #309 + #311 (incremental `@papita/ui` / shims remain)      |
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

`/metrics` stays off on the public API. Helm/`papita-app-lib` blocked on G2–G5 / #298.
Epic close-out SemVer `2.0.0` via `papita release` only after #304 children are done.

## Explicit non-goals (until decided)

- Rewriting domain or application business rules
- Carrier integrations / ML forecasting
- Vendoring patches of `papita-app-lib` to force step 8
