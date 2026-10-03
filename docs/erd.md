# VetPharma Track — Physical ERD (M1 in progress)

Living diagram of tables delivered under **M1 — Data model**. Update this file with each schema FR. Conceptual vocabulary stays in [`context.md`](context.md).

Covered revisions: `0001`–`0018` (FR-1.1 … FR-1.4, FR-2.1 … FR-2.6, FR-3.1 … FR-3.3, FR-3.2 / FR-4.1–4.5 ledger stock, FEFO foundation, near-expiry alerts, FR-5.1 stock transfers, FR-6.1 / FR-6.3 / FR-6.4 physical counts, FR-7.1–7.4 replenishment).

```mermaid
erDiagram
    tenant ||--o{ app_user : owns
    tenant ||--o{ role : owns
    tenant ||--o{ site : owns
    tenant ||--o{ inventory_item : owns
    tenant ||--o{ uom_conversion : owns
    tenant ||--o{ ration : owns
    tenant ||--o{ feed_batch : owns
    tenant ||--o{ supplier : owns
    tenant ||--o{ purchase_order : owns
    tenant ||--o{ inventory_lot : owns
    tenant ||--o{ input_transaction : owns
    tenant ||--o{ stock_transfer : owns
    tenant ||--o{ inventory_count : owns
    tenant ||--o{ inventory_count_line : owns
    tenant ||--o{ stock_policy : owns
    tenant ||--o{ replenishment_request : owns
    tenant ||--o{ scheduled_job_run : owns
    tenant ||--o{ lot_expiry_alert : owns

    app_user ||--o{ user_role : granted
    role ||--o{ user_role : assigned
    site ||--o{ user_role : scopes

    site ||--o{ barn : contains
    barn ||--o{ pen : contains
    pen ||--o{ bin : contains

    inventory_count }o--|| bin : counts
    inventory_count ||--o{ inventory_count_line : has
    inventory_count_line }o--|| inventory_item : counts
    inventory_count_line ||--o{ input_transaction : adjusts
    app_user ||--o{ inventory_count : opens
    app_user ||--o{ input_transaction : approves_adjustment

    stock_policy }o--|| inventory_item : covers
    stock_policy }o--|| bin : scopes
    stock_policy ||--o{ replenishment_request : generates
    app_user ||--o{ replenishment_request : decides
    app_user ||--o{ replenishment_request : dispatches

    inventory_item ||--o| feed_ingredient : extends
    inventory_item ||--o| medical_product : extends
    inventory_item ||--o{ uom_conversion : overrides

    ration ||--o{ ration_line : contains
    feed_ingredient ||--o{ ration_line : included_in
    ration ||--o{ feed_batch : produces

    supplier ||--o{ purchase_order : sells
    site ||--o{ purchase_order : receives
    purchase_order ||--o{ purchase_order_line : contains
    inventory_item ||--o{ purchase_order_line : ordered
    purchase_order_line ||--o{ purchase_order_line_receipt : receives
    purchase_order_line ||--o{ inventory_lot : traces
    bin ||--o{ inventory_lot : stores
    inventory_item ||--o{ inventory_lot : batched
    inventory_lot ||--o{ purchase_order_line_receipt : linked
    inventory_lot ||--o{ input_transaction : moved
    inventory_lot ||--o{ lot_expiry_alert : alerts
    inventory_lot ||--o{ stock_transfer : relocates
    bin ||--o{ input_transaction : located
    inventory_item ||--o{ input_transaction : moved
    purchase_order_line_receipt ||--o| input_transaction : posts
    inventory_item ||--o{ stock_transfer : moved
    bin ||--o{ stock_transfer : source_or_dest
    input_transaction ||--o| stock_transfer : outbound_leg
    input_transaction ||--o| stock_transfer : inbound_leg

    tenant {
        uuid id PK
        string name
        string slug UK
        boolean is_active
        timestamptz created_at
    }

    app_user {
        uuid tenant_id PK_FK
        uuid id PK
        string email
        string password_hash
        boolean is_active
        timestamptz created_at
    }

    role {
        uuid tenant_id PK_FK
        uuid id PK
        string code
        string name
        timestamptz created_at
    }

    user_role {
        uuid tenant_id PK_FK
        uuid user_id PK_FK
        uuid role_id PK_FK
        uuid site_id PK_FK
        timestamptz created_at
    }

    site {
        uuid tenant_id PK_FK
        uuid id PK
        string code
        string name
        boolean is_active
        timestamptz created_at
    }

    barn {
        uuid tenant_id PK_FK
        uuid id PK
        uuid site_id FK
        string code
        string name
        boolean is_active
        timestamptz created_at
    }

    pen {
        uuid tenant_id PK_FK
        uuid id PK
        uuid barn_id FK
        string code
        string name
        boolean is_active
        timestamptz created_at
    }

    bin {
        uuid tenant_id PK_FK
        uuid id PK
        uuid pen_id FK
        string code
        string name
        numeric capacity_quantity
        string capacity_uom
        boolean is_active
        timestamptz created_at
    }

    inventory_item {
        uuid tenant_id PK_FK
        uuid id PK
        string code
        string name
        string item_class
        string base_uom
        boolean is_active
        timestamptz created_at
    }

    feed_ingredient {
        uuid tenant_id PK_FK
        uuid id PK_FK
        string item_class
        timestamptz created_at
    }

    medical_product {
        uuid tenant_id PK_FK
        uuid id PK_FK
        string item_class
        boolean requires_vfd
        int withdrawal_days
        string controlled_schedule
        string storage_condition
        timestamptz created_at
    }

    uom_conversion {
        uuid tenant_id PK_FK
        uuid id PK
        string from_uom
        string to_uom
        uuid item_id FK
        numeric factor
        timestamptz created_at
    }

    ration {
        uuid tenant_id PK_FK
        uuid id PK
        string name
        string target_stage
        int version
        timestamptz created_at
    }

    ration_line {
        uuid tenant_id PK_FK
        uuid id PK
        uuid ration_id FK
        uuid item_id FK
        numeric pct_inclusion
        timestamptz created_at
    }

    feed_batch {
        uuid tenant_id PK_FK
        uuid id PK
        uuid ration_id FK
        string lot_code
        numeric quantity
        string quantity_uom
        timestamptz produced_at
        timestamptz created_at
    }

    supplier {
        uuid tenant_id PK_FK
        uuid id PK
        string code
        string name
        boolean is_active
        timestamptz created_at
    }

    purchase_order {
        uuid tenant_id PK_FK
        uuid id PK
        uuid supplier_id FK
        uuid destination_site_id FK
        string po_number
        timestamptz confirmed_at
        timestamptz created_at
    }

    purchase_order_line {
        uuid tenant_id PK_FK
        uuid id PK
        uuid purchase_order_id FK
        int line_number
        uuid item_id FK
        numeric qty_ordered
        string qty_uom
        numeric unit_cost
        string currency
        timestamptz cancelled_at
        timestamptz created_at
    }

    purchase_order_line_receipt {
        uuid tenant_id PK_FK
        uuid id PK
        uuid purchase_order_line_id FK
        uuid inventory_lot_id FK
        numeric quantity
        string qty_uom
        numeric unit_cost
        string currency
        timestamptz received_at
        timestamptz created_at
    }

    inventory_lot {
        uuid tenant_id PK_FK
        uuid id PK
        uuid item_id FK
        uuid bin_id FK
        uuid purchase_order_line_id FK
        string lot_code
        date expiry_date
        timestamptz received_at
        timestamptz created_at
    }

    input_transaction {
        uuid tenant_id PK_FK
        uuid id PK
        uuid item_id FK
        uuid bin_id FK
        uuid lot_id FK
        string movement_type
        numeric quantity
        string quantity_uom
        numeric unit_cost
        string currency
        timestamptz occurred_at
        uuid purchase_order_line_receipt_id FK
        uuid actor_user_id FK
        uuid corrects_transaction_id FK
        string reason_code
        uuid approved_by_user_id FK
        uuid source_count_line_id FK
        timestamptz created_at
    }

    stock_transfer {
        uuid tenant_id PK_FK
        uuid id PK
        string status
        uuid item_id FK
        uuid lot_id FK
        uuid source_bin_id FK
        uuid destination_bin_id FK
        numeric quantity
        string quantity_uom
        uuid outbound_transaction_id FK
        uuid inbound_transaction_id FK
        uuid actor_user_id FK
        timestamptz initiated_at
        timestamptz completed_at
        timestamptz cancelled_at
        timestamptz created_at
    }

    inventory_count {
        uuid tenant_id PK_FK
        uuid id PK
        uuid bin_id FK
        string status
        uuid actor_user_id FK
        timestamptz opened_at
        timestamptz closed_at
        uuid closed_by_user_id FK
        timestamptz created_at
    }

    inventory_count_line {
        uuid tenant_id PK_FK
        uuid id PK
        uuid count_id FK
        uuid item_id FK
        numeric counted_qty
        numeric expected_qty
        string quantity_uom
        timestamptz created_at
    }

    stock_policy {
        uuid tenant_id PK_FK
        uuid id PK
        uuid item_id FK
        uuid bin_id FK
        numeric average_daily_demand
        numeric lead_time_days
        numeric safety_stock
        string quantity_uom
        boolean is_active
        timestamptz created_at
    }

    replenishment_request {
        uuid tenant_id PK_FK
        uuid id PK
        uuid stock_policy_id FK
        string status
        int version
        numeric suggested_qty
        string quantity_uom
        timestamptz decided_at
        uuid decided_by_user_id FK
        timestamptz dispatched_at
        uuid dispatched_by_user_id FK
        timestamptz created_at
    }

    scheduled_job_run {
        uuid tenant_id PK_FK
        uuid id PK
        string job_name
        string status
        timestamptz started_at
        timestamptz finished_at
        int alerts_emitted
        int alerts_skipped
        string error_message
        timestamptz created_at
    }

    lot_expiry_alert {
        uuid tenant_id PK_FK
        uuid id PK
        uuid lot_id FK
        uuid item_id
        uuid bin_id
        date expiry_date
        int within_days
        date as_of_date
        timestamptz emitted_at
        timestamptz created_at
    }

    animal_group {
        uuid tenant_id PK_FK
        uuid id PK
        uuid site_id FK
        string code
        string name
        boolean is_active
        timestamptz created_at
    }

    vfd {
        uuid tenant_id PK_FK
        uuid id PK
        string authorization_code
        int version
        uuid item_id FK
        uuid animal_group_id FK
        decimal dose_limit
        string dose_uom
        timestamptz valid_from
        timestamptz valid_to
        timestamptz revoked_at
        uuid issued_by_user_id FK
        timestamptz created_at
    }

    vfd_expiry_alert {
        uuid tenant_id PK_FK
        uuid id PK
        uuid vfd_id FK
        int within_days
        timestamptz valid_to
        timestamptz as_of_at
        uuid correlation_id
        timestamptz emitted_at
        timestamptz created_at
    }

    dose_limit_alert {
        uuid tenant_id PK_FK
        uuid id PK
        uuid vfd_id FK
        int threshold_ratio_bps
        decimal consumed_dose
        decimal dose_limit
        uuid correlation_id
        timestamptz emitted_at
        timestamptz created_at
    }
```

## Receipt Intelligence foundation (0047)

Evidence and workflow only. Increment 1 has no purchase-order, lot, or ledger columns.

```mermaid
erDiagram
    supplier ||--o{ receipt_import : selected_for
    site ||--o{ receipt_import : destination
    barn ||--o{ receipt_import : context
    receipt_document_bundle ||--o{ receipt_import : evidence
    receipt_import ||--o{ receipt_extraction_run : extracts
```

- `receipt_document_bundle`: original PDF bytes (`content`), server `storage_key`, unique `(tenant_id, sha256)`, RLS.
- `receipt_import`: `uploaded` draft plus the full state-machine check. `source_bundle_id` is null until the PDF is stored. Several imports may reference one bundle (0049 drops the one-import unique key). Finalization columns are not in this revision.
- `receipt_extraction_run`: pending, running, succeeded, or failed. Increment 2 fills `blocking_codes`, `invoice_numbers`, and `submission_blocked`.
- `receipt_page_artifact`, `receipt_invoice_segment`, `receipt_table_segment`, `receipt_import_line_fragment`, `receipt_total_component` (0048): evidence for one run. Page artifacts store positioned `tokens` (0049). An ambiguous span is one segment, not a second `receipt_import`.

## Notes

- Tenant-owned tables use composite PK `(tenant_id, id)` and composite FKs that include `tenant_id` (FR-1.1).
- Location chain is `site → barn → pen → bin` (FR-1.3). Farm/site authorization attaches at `site` via `user_role.site_id` (FR-1.4).
- Catalog: `inventory_item.item_class` is immutable; feed/medical classes require a matching 1:1 subtype row at commit (FR-2.1). `supply` has no subtype table. `medical_product` stores `requires_vfd`, `withdrawal_days`, `controlled_schedule`, and `storage_condition` with CHECKs (FR-2.2).
- Soft-deactivate (FR-2.4): hard DELETE of `inventory_item` is rejected; retire with `is_active = false`. Active-list queries default to active rows in the catalog repository; deactivated rows remain readable by id for audit.
- UoM: `uom_conversion` is directional; `item_id` null = universal factor, non-null = item override that wins for the same pair (FR-2.3). No silent inverse. Factor snapshots on ledger movements remain a follow-up when UoM is applied at write time.
- Feed mill (FR-2.5–2.6): `ration` versions and `ration_line` percentages are immutable; lines FK to `feed_ingredient`; deferred triggers require inclusion totals of 100 per version. `feed_batch` retains ration version, mill `lot_code`, produced quantity, and `produced_at`, and is immutable. **Mill ≠ barn:** `feed_batch` has no bin/location FK and no balance column; barn stock appears only via later ledger receipt/transfer (invariant 13).
- Procurement (FR-3.1): `supplier` + `purchase_order` + `purchase_order_line`. PO destination is `site` (auth boundary). **No writable PO `status`** — header status is derived from `confirmed_at` and receipt facts (FR-3.3). Lines carry ordered qty, UoM, unit cost, ISO currency, and optional `cancelled_at`.
- Partial receipts (FR-3.3): `purchase_order_line_receipt` stores each receipt fact (`quantity`, UoM, actual cost/currency, `received_at`, optional `inventory_lot_id`). Line `qty_received` and line/PO statuses are derived; no `qty_received` or status columns on the line/header. Schema does not clamp totals to `qty_ordered`. **DEC-4:** over-receipt is an explicit derived exception (`OVER_RECEIVED`); not blocked in v1. **DEC-5:** receipt ledger rows require `purchase_order_line_receipt_id` (no off-PO receipt path).
- Lots + ledger (FR-3.2 / FR-4.1 / FR-4.3): `inventory_lot` has **no** balance column; `input_transaction` is the signed append-only ledger. Receipt requires lot + cost + PO receipt link; stock-outs and `transfer_in` require `lot_id`. UPDATE/DELETE blocked by triggers; corrections are `adjustment` rows with `corrects_transaction_id`.
- Stock / bin content (FR-4.4 / **DEC-6**): derived `bin_contents` groups by `item_id` with positive on-hand — multi-product bins are allowed; no single-product `bin_current_content` assumption.
- Transfers (FR-5.1): `stock_transfer` status `initiated|completed|cancelled`. Completed rows require two distinct ledger leg FKs; initiated/cancelled require both null. Deferred trigger enforces equal-magnitude opposite `transfer_out`/`transfer_in` legs for the same item/lot/bins/quantity. V1 relocates full lots (`inventory_lot.bin_id` updated on complete).
- Counts (FR-6.1 / FR-6.4): `inventory_count` status `open|closed` at a bin; lines store `counted_qty` and snapshot `expected_qty` only on close. Variance is derived (`counted − expected`), never an editable column. Count-sourced ledger adjustments require `reason_code`, `approved_by_user_id`, `actor_user_id`, and `source_count_line_id` (unique per line); optional `corrects_transaction_id` for offsets. Closed counts/lines are structurally immutable (triggers); `expected_qty` cannot be rewritten after snapshot.
- Replenishment (FR-7.1–7.4): `stock_policy` stores `average_daily_demand`, `lead_time_days`, and `safety_stock` per `(item, bin)` — **no writable reorder-point column**; reorder point is `demand × lead_time_days + safety_stock`. `replenishment_request` status `draft|approved|rejected|dispatched` with optimistic `version`; at most one open draft per policy (partial unique index). Approval/reject require matching `expected_version` (`STALE_VERSION`); dispatch without approval is refused; evaluation creates drafts only and never auto-approves or dispatches.
- Near-expiry (FR-4.5): `lot_expiry_alert` unique on `(tenant_id, lot_id, within_days)` with composite FKs to lot, item, and bin; only positive on-hand lots qualify; `scheduled_job_run` records succeeded and failed outcomes.
- Compliance (FR-8.x): `animal_group` at a site; `vfd` immutable versions with `revoked_at` (BEFORE UPDATE/DELETE trigger allows only null→set `revoked_at`); `site.timezone` for farm-local withdrawal; ledger evidence columns `vfd_id`/`vfd_version`/`animal_group_id`; `vfd_expiry_alert` and `dose_limit_alert` dedupe FR-8.4 operational alerts; durable publish uses `outbox_event`.
- Reliability (FR-9.1 / FR-9.2 / NFR-3.2): `outbox_event` stores type, tenant, aggregate, correlation, JSON payload, publish state, and attempt metadata in the same transaction as domain writes (consume, receive, transfer lifecycle, counts, replenishment, stock-policy, role grants); Postgres-polling relay marks `published` only after confirmed delivery. `idempotency_record` stores tenant-scoped `Idempotency-Key` → payload hash + HTTP response for safe retries. Scheduled alert tables remain operational dedupe for scans.
