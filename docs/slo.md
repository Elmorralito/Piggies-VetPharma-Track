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
- `ix_input_txn_receipt_lot_cost` (partial, receipt legs; prices lots for Insights)

### Insights reads

Verified by the opt-in benchmark `tests/persistence/test_insights_benchmark.py`
(`INSIGHTS_BENCHMARK=1`; see `docs/ops-dashboard-strategy.md` §10). The fixture is a
tenant with 5 sites, 4 barns per site, 50 bins per barn, 300 items, 20,000 lots,
5,000 purchase-order lines, and **500,000** ledger legs over 24 months. Each read goes
through the HTTP API (auth, scope, settings, SQL, JSON), 50 iterations after a warm-up.
Optional `currency` (and other shared dimension filters) must keep the same p95 envelope;
the lot-cost EXPLAIN gate expects index `ix_input_txn_receipt_lot_cost`.

| Read                                           | p95 target |
| ---------------------------------------------- | ---------- |
| `GET /v1/insights/overview` (tenant, 3 months) | < 1,000 ms |
| `GET /v1/insights/purchasing` (12 months)      | < 1,000 ms |
| `GET /v1/insights/stock` (one site)            | < 500 ms   |
| `GET /v1/insights/stock` (tenant, by barn)     | < 1,200 ms |
| `GET /v1/insights/waste` (tenant, 12 months)   | < 800 ms   |
| `GET /v1/insights/expiry` (tenant)             | < 500 ms   |
| `GET /v1/consumption-tracking/summary`         | < 750 ms   |
| Response payload (any read)                    | < 300 KB   |

Measure on a quiet host: a CPU-saturated machine inflates p95 several-fold without
any change to the queries.

## Dependency failure policy

| Dependency     | Ledger writes                                        | Reads / projectors        |
| -------------- | ---------------------------------------------------- | ------------------------- |
| PostgreSQL     | **Hard** — writes fail closed                        | Hard                      |
| Redis          | **Not required** (optional future idempotency cache) | Not required              |
| Message broker | **Not required** — outbox stays `pending`            | Relay/projector lag grows |

`/health/ready` only checks Postgres. Redis/broker never gate readiness.

## Deployment verification

1. Migrate to Alembic head (`alembic upgrade head`; `0085_receipt_lot_cost_index` at the time of the Insights read API).
2. Probe `/health/live` (200) and `/health/ready` (200 with Postgres up).
3. Confirm ledger write succeeds while outbox sink/broker is failing (events remain pending)
   — covered by `test_ledger_write_survives_broker_outage`.
4. Confirm `/health` reports `outbox_lag_seconds_max` after intentional relay pause.
