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

### A. Prod B4 overlay

|        |                                                                                                                                                                           |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Why    | Hardened `ENVIRONMENT=prod` refuses boot without `ALLOWED_HOSTS`                                                                                                          |
| Scope  | `deploy/helm/piggies-vetpharma/values.public.yaml` — add `ENVIRONMENT: "prod"` and `ALLOWED_HOSTS: '["piggies-vetpharma-backend","127.0.0.1"]'` (same pattern as preprod) |
| Gate   | **Human approval** — edits `deploy/`                                                                                                                                      |
| Verify | Helm lint/template; boot smoke on preprod-shaped hosts first                                                                                                              |

### B. Deep `papita.auth` (JWT / Cognito / OAuth / session store)

Facades only; keep Cognito JWKS, Hosted UI, OAuth, owned HS256 claims, and Redis session
semantics. Highest regression risk — track under `papita-unified-auth`, not a drive-by.

### C. Idempotency / outbox **table** swaps

App `idempotency_record` / `outbox_event` schemas differ from framework tables. Keep app
stores until a dedicated migration + dual-write plan exists (**human approval** for shared DB).

### D. Metrics / step 8

`/metrics` stays off on the public API. Helm/`papita-app-lib` blocked on G2–G5 / #298.
Epic close-out SemVer `2.0.0` via `papita release` only after #304 children are done.

## Explicit non-goals (until decided)

- Rewriting domain or application business rules
- Carrier integrations / ML forecasting
- Vendoring patches of `papita-app-lib` to force step 8
