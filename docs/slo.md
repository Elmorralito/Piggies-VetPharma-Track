# SLOs, SLIs, and error budget for ledger / query paths (NFR-3.1).

## Availability SLO

- **Target:** 99.9% monthly availability for ledger write APIs
  (`POST /v1/stock/consume`, transfers, counts, replenishment mutations).
- **Error budget:** 0.1% ≈ 43.2 minutes / 30-day month.
- **Burn alerts (recommended):** page when 2% of monthly budget is consumed in 1 hour.

## SLIs

| SLI                        | Measurement                    | Source                                     |
| -------------------------- | ------------------------------ | ------------------------------------------ |
| Ledger write success ratio | non-5xx / total write requests | API access logs / gateway                  |
| Stock-on-hand latency      | p95 duration_ms                | `QueryLatencyRecorder` + `/health` metrics |
| FEFO selection latency     | p95 lock+allocate              | `fefo_selection_duration_seconds`          |
| Scheduled scan headroom    | 1 − duration/interval          | `scheduled_scan_headroom_ratio`            |
| Outbox lag                 | oldest pending outbox age      | `outbox_lag_seconds`                       |
| Projector lag              | oldest unprojected outbox age  | `projector_lag_seconds`                    |

## Latency targets (representative scale)

Documented scale for NFR-2.1 / NFR-2.2 verification (enforced in persistence tests):

- **Stock-on-hand:** **10,000** `input_transaction` rows for one `(tenant, item, bin)`;
  p95 < **200 ms**.
- **FEFO:** **500** active lots for one `(tenant, item, bin)` with row locks held;
  p95 < **100 ms**.

Indexes supporting these plans:

- `ix_input_txn_tenant_item_bin_occurred_at`
- `ix_input_txn_tenant_id_lot_id`
- `ix_inventory_lot_tenant_item_bin_fefo`

## Dependency failure policy

| Dependency     | Ledger writes                                        | Reads / projectors        |
| -------------- | ---------------------------------------------------- | ------------------------- |
| PostgreSQL     | **Hard** — writes fail closed                        | Hard                      |
| Redis          | **Not required** (optional future idempotency cache) | Not required              |
| Message broker | **Not required** — outbox stays `pending`            | Relay/projector lag grows |

`/health/ready` only checks Postgres. Redis/broker never gate readiness.

## Deployment verification

1. Migrate to Alembic head (`0022_drop_redundant_indexes`).
2. Probe `/health/live` (200) and `/health/ready` (200 with Postgres up).
3. Confirm ledger write succeeds while outbox sink/broker is failing (events remain pending)
   — covered by `test_ledger_write_survives_broker_outage`.
4. Confirm `/health` reports `outbox_lag_seconds_max` after intentional relay pause.
