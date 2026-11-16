# Horizontal scaling notes for API workers and background jobs (NFR-6.1 / NFR-6.2).

## Stateless API workers

- FastAPI workers hold **no sticky session state**. Auth is JWT; authorization
  grants and idempotency records live in PostgreSQL.
- Process-local objects (`InMemoryQueryLatencyRecorder`, `InMemoryPlatformMetrics`)
  are observability-only and must not store domain or session data.
- Optional Redis may cache idempotency lookups later; the durable source of truth
  remains `idempotency_record`.

## Shared state

| Concern                    | Store                                                       |
| -------------------------- | ----------------------------------------------------------- |
| Domain state / ledger      | PostgreSQL                                                  |
| Idempotency keys           | PostgreSQL (`idempotency_record`)                           |
| Domain events              | PostgreSQL outbox (`outbox_event`)                          |
| Projector high-water marks | PostgreSQL (`projector_checkpoint`)                         |
| Projected stock summaries  | PostgreSQL (`read_model_stock_on_hand`) — non-authoritative |

## Multi-replica background work

- Outbox relay claims with `FOR UPDATE SKIP LOCKED` so multiple replicas do not
  double-publish the same event (covered by
  `test_concurrent_outbox_relays_skip_locked`).
- Stock projector takes a per-tenant `pg_advisory_xact_lock`, advances
  `projector_checkpoint`, and claims events with `SKIP LOCKED` so replicas
  neither skip nor double-apply (covered by
  `test_concurrent_projectors_do_not_double_process`).
- Scheduled scans open one short-lived DB session per tenant and commit/close
  before the next tenant — no in-memory cross-request sessions. Alert tables
  are the operational dedupe store (safe under dual-run).
- Receipt extraction leases one pending run with `FOR UPDATE SKIP LOCKED`. A
  missing PDF fails that run so the queue moves on. Replicas do not share an
  in-memory job.

Task names, crons, and which Hatchet worker runs them:
[orchestrator-tasks.md](orchestrator-tasks.md). Shared lab control plane:
Papita `docs/ORCHESTRATOR.md`.

## Withdrawal clearance exception

`GET /v1/compliance/animal-groups/{id}/withdrawal-clearance` is always computed
live from ledger facts and returns `Cache-Control: no-store`. It must not be
served from the stock read model or any HTTP cache.
