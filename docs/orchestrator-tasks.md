# Orchestrator tasks (Piggies)

Hatchet **workflow/task definitions** owned by this repo. Hub topology, sizing, DNS, metadata DB, and multi-app onboarding live in Papita lab:

**[`papita-terraform-proxmox-lab` → `docs/ORCHESTRATOR.md`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/blob/main/docs/ORCHESTRATOR.md)**

Workers dial `hatchet-lite-grpc.orchestrator.svc.cluster.local:7070` with a namespace Secret (`HATCHET_CLIENT_TOKEN`). Chart flags: `orchestrator.heavy` / `orchestrator.realtime`.

Code: `modules/backend/src/piggies_vetpharma_track/infrastructure/orchestrator/`.

## Task catalog

| Task name                 | Trigger                                                    | Worker                  | Issue | Domain entrypoint                             |
| ------------------------- | ---------------------------------------------------------- | ----------------------- | ----- | --------------------------------------------- |
| `receipt-extract`         | API enqueue after `queue_extraction` commit                | `orchestrator-heavy`    | #171  | `run_receipt_extraction_for_tenant`           |
| `lot-expiry-scan`         | Cron (`LOT_EXPIRY_SCAN_CRON`, default hourly)              | `orchestrator-realtime` | #173  | `run_lot_expiry_scan_all_tenants`             |
| `vfd-expiry-scan`         | Cron (`VFD_EXPIRY_SCAN_CRON`, default `:05` hourly)        | `orchestrator-realtime` | #173  | `run_vfd_expiry_scan_all_tenants`             |
| `reorder-policy-eval`     | Cron (`REORDER_POLICY_EVAL_CRON`, default daily 06:00)     | `orchestrator-realtime` | #173  | `run_reorder_policy_eval_all_tenants`         |
| `outbox-relay`            | Cron (`OUTBOX_RELAY_CRON`, default every 15s / 6-field)    | `orchestrator-realtime` | #174  | `run_outbox_relay_all_tenants` + Cognito sink |
| `stock-projector`         | Cron (`STOCK_PROJECTOR_CRON`, default every 15s / 6-field) | `orchestrator-realtime` | #174  | `run_stock_projector_all_tenants`             |
| _(planned)_ export/import | API enqueue + artifact                                     | `orchestrator-heavy`    | #175  | Insights bulk I/O                             |

## Invariants (app-side)

- API stays enqueue-only / UoW + outbox emit; no full-tenant scans or OCR on the request path.
- Dual-run with legacy CLI roles (`receipt-extract`, `scans`, `outbox`, `projector`) is safe via `FOR UPDATE SKIP LOCKED`, alert-table dedupe, and projector advisory locks.
- Reorder eval still inserts at most one **draft** replenishment request (never auto-approves).
- Cron expressions and slot counts are Settings / Helm env; see `Settings` and `deploy/helm/piggies-vetpharma/values.yaml`.
