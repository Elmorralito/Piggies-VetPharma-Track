# Idempotency and outbox table swap: plan (#297 item 13)

Status: **plan only**. No schema, migration or code change has been made. Executing any step
below needs explicit human approval because it touches the shared database.

## Current state

| Concern              | App (in use today)                                                                        | Framework (`papita.data`, v0.2.0)                                                                |
| -------------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Idempotency table    | `idempotency_record` (`IdempotencyRecord`)                                                | `idempotency_keys` (`idempotency_table()`)                                                       |
| Idempotency key      | `(tenant_id, idempotency_key)` unique, plus `payload_hash` (64 hex)                       | `(tenant_id, principal_id, method, route, key)` primary key                                      |
| Idempotency response | `response_status`, `response_body` (JSONB, NOT NULL)                                      | `status_code`, `response_body`, `response_headers`, `expires_at` (TTL 24 h)                      |
| Tenant scoping       | FK to `tenant.id`, composite PK with `tenant_id`, RLS per migration                       | `tenant_id` is a plain `String(64)`, no FK, RLS optional                                         |
| Outbox table         | `outbox_event` (`OutboxEvent`)                                                            | `outbox_events` (`outbox_table()`)                                                               |
| Outbox state         | `publish_status` in (`pending`, `published`), `attempt_count`, tenant FK, JSONB `payload` | `status` (`pending`/`sent`/`dead`), `attempts`, `topic`, `available_at`, `sent_at`, `last_error` |
| Outbox writer        | Same transaction as the use case (`OutboxEvent` rows)                                     | `OutboxWriter.add()` in the caller's session                                                     |
| Relay                | App worker claim logic (pending claim index)                                              | `OutboxRelay.relay_once()`                                                                       |

The two sets are **not schema-compatible**. Column names, types, keys, tenant semantics and
state values all differ, so there is no drop-in swap.

## Behavioural differences to decide on before any swap

1. **Idempotency scope.** The app scopes a key to the tenant only. The framework also scopes to
   principal, method and route. A key reused on a different route or by another user is a
   conflict today and would be a fresh request under the framework. This is a security-relevant
   change and must be an explicit decision.
2. **Payload check.** The app stores `payload_hash` and rejects a same-key request with a
   different body. Confirm the framework store does the same before relying on it.
3. **Tenant isolation.** The app enforces FK and RLS on both tables. The framework tables have
   no FK and RLS is optional. Swapping would drop an isolation guarantee unless RLS is added
   through `papita.data.migrations.enable_tenant_rls(table)`.
4. **Outbox semantics.** The app's `publish_status` / `attempt_count` and the framework's
   `status` / `attempts` differ, and the relay retry and dead-letter behaviour differs. The
   app's publishers and projectors read the app columns.
5. **Crash safety.** Outbox rows must still commit in the same transaction as the business write.
   The framework writer does this only if it is given the same session.

## Options

- **A (recommended): keep the app stores.** Keep `idempotency_record` and `outbox_event`. They
  already meet the platform contracts (tenant FK, RLS, idempotency on unsafe routes, outbox in the
  same transaction). Record the decision in `papita-adoption-pending.md` item C.
- **B: swap to framework tables.** Only if the framework contract is needed for a shared
  behaviour. Requires the steps below.

## Steps for option B (each gated on human approval)

1. Add a new migration creating `idempotency_keys` and `outbox_events` with the framework
   definitions, plus RLS on any table with `tenant_id`. Run only against a local throwaway
   database first.
2. Add a dual-write adapter behind a feature flag: new writes go to both app and framework
   tables. Reads stay on the app tables.
3. Backfill: copy in-flight rows (unexpired idempotency keys; `pending` outbox events) and
   verify counts and hashes against the app tables.
4. Cut reads and the relay over to the framework tables. Keep dual-write for one release.
5. Stop writing to the app tables. Remove the app models only after the rollback window closes.

Rollback at each step: turn the flag off (writes return to the app tables). Do not drop the app
tables until step 5 is complete and approved.

## Tests required before step 4

- Unit: idempotency replay, payload-mismatch conflict, cross-route and cross-principal behaviour
  (the decision in point 1 above).
- Architecture: RLS-coverage test passes for every table with `tenant_id`; the route-policy test
  still requires `IdempotencyKey` on unsafe routes.
- Integration (Docker, runs in CI): outbox same-transaction guarantee, relay retry and dead-letter.

## Decisions needed from a human

1. Choose option A or B.
2. If B: accept the cross-principal and cross-route scope change (point 1).
3. If B: approve the migration in each environment and the backfill window.
