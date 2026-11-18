# Orchestrator tasks (Piggies)

Hatchet **workflow/task definitions** owned by this repo. Hub topology, sizing, DNS, metadata DB, and multi-app onboarding live in Papita lab:

**[`papita-terraform-proxmox-lab` → `docs/ORCHESTRATOR.md`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/blob/main/docs/ORCHESTRATOR.md)**

Workers dial `hatchet-lite-grpc.orchestrator.svc.cluster.local:7070` with a namespace Secret (`HATCHET_CLIENT_TOKEN`). Chart flags: `orchestrator.heavy` / `orchestrator.realtime`.

Code: `modules/backend/src/piggies_vetpharma_track/infrastructure/orchestrator/`.

## Task catalog

| Task name                   | Trigger                                                    | Worker                  | Issue | Domain entrypoint                             |
| --------------------------- | ---------------------------------------------------------- | ----------------------- | ----- | --------------------------------------------- |
| `receipt-extract`           | API enqueue after `queue_extraction` commit                | `orchestrator-heavy`    | #171  | `run_receipt_extraction_for_tenant`           |
| `lot-expiry-scan`           | Cron (`LOT_EXPIRY_SCAN_CRON`, default hourly)              | `orchestrator-realtime` | #173  | `run_lot_expiry_scan_all_tenants`             |
| `vfd-expiry-scan`           | Cron (`VFD_EXPIRY_SCAN_CRON`, default `:05` hourly)        | `orchestrator-realtime` | #173  | `run_vfd_expiry_scan_all_tenants`             |
| `reorder-policy-eval`       | Cron (`REORDER_POLICY_EVAL_CRON`, default daily 06:00)     | `orchestrator-realtime` | #173  | `run_reorder_policy_eval_all_tenants`         |
| `outbox-relay`              | Cron (`OUTBOX_RELAY_CRON`, default every 60s / 6-field)    | `orchestrator-realtime` | #174  | `run_outbox_relay_all_tenants` + Cognito sink |
| `stock-projector`           | Cron (`STOCK_PROJECTOR_CRON`, default every 60s / 6-field) | `orchestrator-realtime` | #174  | `run_stock_projector_all_tenants`             |
| `receipt-extract-reconcile` | Cron (`RECEIPT_EXTRACT_RECONCILE_CRON`, default `*/5`)     | `orchestrator-heavy`    | #171  | Drain stranded `pending` if API enqueue fails |
| `insights-async-job`        | API enqueue (`POST /v1/insights/jobs/...`) + poll/artifact | `orchestrator-heavy`    | #175  | Insights CSV/settings I/O                     |

## Invariants (app-side)

- API stays enqueue-only / UoW + outbox emit; no full-tenant scans or OCR on the request path.
- Legacy CLI Deployments (`workerOutbox`, `workers.projector|scans|receiptExtract`) are **off** in preprod/public values after hub cutover; Hatchet owns those roles. SKIP LOCKED / alert dedupe / projector advisory locks still make a temporary dual-run safe if re-enabled.
- Reorder eval still inserts at most one **draft** replenishment request (never auto-approves).
- Cron expressions and slot counts are Settings / Helm env; see `Settings` and `deploy/helm/piggies-vetpharma/values.yaml`.

## Insights async jobs (#175)

| Concern        | Detail                                                                                                                                                                                                                                            |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Enqueue        | `POST /v1/insights/jobs/export/{kind}` or `POST /v1/insights/jobs/import/settings` with `Idempotency-Key`                                                                                                                                         |
| Poll           | `GET /v1/insights/jobs/{id}` → `queued` / `running` / `succeeded` / `failed`                                                                                                                                                                      |
| Artifact       | `GET /v1/insights/jobs/{id}/artifact` (CSV or JSON text; tenant + permission scoped)                                                                                                                                                              |
| Worker         | `insights-async-job` on `orchestrator-heavy` when `orchestrator.insightsJobsEnabled`                                                                                                                                                              |
| Fallback       | If the flag is off, the API runs the job inline in the request session (labs without Hatchet)                                                                                                                                                     |
| Size / timeout | Artifact stored as text on the job row; keep exports within normal Insights `limit` (≤500). UI polls up to 5 minutes. Heavy worker slots default to 1 — queue behind receipt extract if both are busy.                                            |
| Retry          | Failed jobs stay `failed`. Retry = new enqueue (new `Idempotency-Key`). Identical key + payload replays the stored response without a second side effect. Settings import uses expected versions so a fresh key re-applies only when still valid. |
| Sync routes    | `GET …/export` and sync settings import/export remain for unmigrated clients but are **deprecated**; the web UI uses the jobs API.                                                                                                                |
