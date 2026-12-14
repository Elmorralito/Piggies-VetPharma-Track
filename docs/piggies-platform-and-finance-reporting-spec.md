# Piggies VetPharma Track — Platform Architecture & Finance Reporting Integration Specification

## 1. Executive Summary & Platform Lifecycle

**Piggies VetPharma Track** (`piggies-vetpharma-track`) is a standalone, multi-tenant veterinary and farm-supply inventory platform purpose-built for swine breeding and grow-finish operations across the full production lifecycle:

```mermaid
flowchart LR
    A["Gilt Intake"] --> B["Farrow"]
    B --> C["Wean"]
    C --> D["Grow-Finish"]
    D --> E["Load"]
```

### Core Architectural Philosophy

1. **Immutable Ledger as the Single Source of Truth**: Stock on hand, lot balances, bin contents, inventory valuation, and management KPIs are **never** stored as mutable balance columns. Every physical movement is recorded as a signed, append-only entry in `input_transaction`, and every balance or financial metric is derived at read time.
2. **Defense-in-Depth Multi-Tenancy**: Every tenant-owned table enforces composite primary keys `(tenant_id, id)`, composite foreign keys across every ownership edge, and PostgreSQL `FORCE` Row-Level Security (`piggies_app` role with `app.tenant_id` GUC).
3. **Human-in-the-Loop Operational Controls**: Veterinary Feed Directives (VFDs) are never auto-selected when overlapping authorizations exist, replenishment requests are generated as drafts requiring human approval before dispatch, and receipt-intelligence PDF extractions remain unauthoritative drafts until an explicit purchase-order line receipt is recorded.
4. **Strict Separation of Concerns**:
   - **Backend** (`modules/backend/src/piggies_vetpharma_track/`): Python 3.14, FastAPI presentation layer (`presentation/api/`), transactional application handlers (`application/use_cases/`), pure domain logic (`domain/`), and SQLAlchemy/Alembic persistence (`infrastructure/persistence/`).
   - **Frontend** (`modules/frontend/`): Next.js App Router operational workbench using an `httpOnly` BFF session cookie (no JWTs in `localStorage`).

```mermaid
flowchart TB
    subgraph Frontend["Next.js App Router Workbench (modules/frontend)"]
        UI_Ops["Operational Views (Stock, Procurement, Mill, Compliance)"]
        UI_Insights["Insights & Dashboard (/insights/*)"]
        BFF["Next.js BFF Proxy (httpOnly Session Cookie)"]
    end

    subgraph FinanceConsumer["External Finance Model Pipeline"]
        FinIngest["Finance Data Collector (JSON / BSON Producer)"]
        FinModel["Finance Analytical / Forecasting Model"]
    end

    subgraph Backend["FastAPI Backend (modules/backend)"]
        API["Presentation Routers (/v1/*)"]
        AppLayer["Application Use Cases & Unit of Work"]
        Domain["Pure Domain (Ledger, FEFO, VFD, Insights KPIs, FX)"]
        Infra["SQLAlchemy Repositories + Outbox Relay + Workers"]
    end

    subgraph DB["PostgreSQL (FORCE RLS: app.tenant_id)"]
        Ledger[("input_transaction (Append-Only Ledger)")]
        PO[("purchase_order / line / receipt")]
        Lots[("inventory_lot")]
        Config[("insights_* / fx_* / outbox_event")]
    end

    UI_Ops --> BFF
    UI_Insights --> BFF
    BFF -->|Bearer JWT| API
    FinIngest -->|API Access Token: insights.view + insights.cost.view + insights.export| API
    FinIngest -->|JSON / BSON Streams| FinModel
    API --> AppLayer
    AppLayer --> Domain
    AppLayer --> Infra
    Infra --> Ledger
    Infra --> PO
    Infra --> Lots
    Infra --> Config
```

---

## 2. Module-by-Module Breakdown (Business & Technical Perspectives)

The platform is organized into **12 bounded contexts**. Below is the business purpose and technical design of each module.

### 2.1 Identity & Authorization (`domain/identity`, `routers/auth.py`, `routers/authorization.py`, `routers/api_access_tokens.py`)

- **Business Perspective**: Isolates organizations (`tenant`) and governs who can perform farm operations or view sensitive financial metrics. Operational staff (`barn_staff`, `inventory_manager`, `approver`, `veterinarian`) are granted permissions scoped to specific farms/sites, while `Director` users hold read-only analytical permissions (`insights.view`, `insights.cost.view`, `insights.export`) across a configurable organizational horizon.
- **Technical Perspective**:
  - **Authentication**: Issues HS256 JWTs (`JWT_SECRET_KEY` ≥ 32 chars) via password (`Argon2` hash in `app_user.password_hash`), Cognito, or OAuth (Google/GitHub verified email → short-lived tenant choice ticket → tenant-bound session JWT).
  - **Service-to-Service Tokens**: Personal and integration API tokens (`POST /v1/authorization/api-tokens`) provide long-lived bearer credentials with revocable prefixes (`token_prefix`), expiration windows, and audit tracking.
  - **Authorization**: Site role grants live in `user_role (tenant_id, user_id, role_id, site_id)`. All state-changing operations reload live grants from PostgreSQL rather than trusting JWT claims.

### 2.2 Location Hierarchy (`domain/locations`, `routers/locations.py`)

- **Business Perspective**: Models the physical topology of swine operations so stock is tracked down to the exact storage bin while rolling up cleanly to pens, barns, and sites (farms) for financial and operational reporting.
- **Technical Perspective**:
  - Four chained tables with composite foreign keys: `site → barn → pen → bin`.
  - `site` is the authorization boundary and carries an IANA `timezone` used for withdrawal-period calculations.
  - `bin` supports optional paired capacity constraints (`capacity_quantity`, `capacity_uom`) and holds multiple products concurrently (**DEC-6**).

### 2.3 Catalog & Units of Measure (`domain/catalog`, `routers/catalog.py`, `routers/admin_uom.py`)

- **Business Perspective**: Maintains the canonical product master across feed ingredients, regulated veterinary medications/vaccines, and general barn consumables, along with unit conversions (e.g., packages to mL or tons to kg) and cross-item grouping via Reference Products.
- **Technical Perspective**:
  - `inventory_item` has an immutable `item_class` (`feed_ingredient`, `medical_product`, `supply`) enforced by database triggers and a `BEFORE DELETE` trigger that forbids hard deletion (`is_active = false` soft-deactivation).
  - 1:1 subtype tables (`feed_ingredient`, `medical_product`) share `(tenant_id, id)` and enforce class alignment via deferred constraint triggers.
  - `uom_conversion` stores directional `from_uom → to_uom` factors; item-specific rows (`item_id IS NOT NULL`) override tenant-universal rows (`item_id IS NULL`). Conversion factors are snapshotted onto ledger rows at write time so historical quantities never shift.

### 2.4 Feed Mill (`domain/feed_mill`, `routers/feed_mill.py`)

- **Business Perspective**: Separates feed manufacturing from barn inventory. Nutritionists define versioned ration recipes targeted at specific production stages (e.g., lactation, nursery, finisher), and mill operators record manufactured batches (`feed_batch`).
- **Technical Perspective**:
  - `ration` (`name`, `version`, `target_stage`) and `ration_line` (`pct_inclusion` referencing `feed_ingredient`) are immutable (`BEFORE UPDATE` triggers). Deferred constraint triggers enforce `SUM(pct_inclusion) = 100` at transaction commit.
  - `feed_batch` records manufactured `lot_code`, `quantity`, and `produced_at` with **no** bin FK or balance column (**Invariant 13**). Moving mill output into barn bins occurs strictly through ledger receipts/transfers.

### 2.5 Procurement & Receipt Intelligence (`domain/procurement`, `routers/procurement.py`, `routers/receipt_imports.py`)

- **Business Perspective**: Tracks supplier purchasing from PO creation through partial or repeated deliveries, capturing actual receipt-time unit cost and currency for inventory valuation. Includes AI-assisted PDF delivery-note extraction (`receipt-intake`) to accelerate barn receiving without bypassing human verification.
- **Technical Perspective**:
  - `purchase_order` header status (`DRAFT`, `CONFIRMED`, `PARTIALLY_RECEIVED`, `FULLY_RECEIVED`) is derived dynamically from `confirmed_at` and line receipt sums—never stored in a mutable status column.
  - `purchase_order_line_receipt` records each delivery fact with actual `unit_cost` ≥ 0 and ISO-4217 `currency`. Over-receipts (`qty_received > qty_ordered`) are permitted as explicit exceptions (**DEC-4**, `OVER_RECEIVED`).
  - Off-PO/unsolicited receipts are blocked at the DB level (**DEC-5**): every `movement_type = 'receipt'` row in `input_transaction` requires a `purchase_order_line_receipt_id`.

### 2.6 Inventory Lots & Expiry (`domain/lots`, `application/use_cases/scan_lots_nearing_expiry.py`)

- **Business Perspective**: Ensures batch-level traceability from supplier PO line to barn bin and animal treatment, enforcing First-Expiry, First-Out (FEFO) usage and surfacing near-expiry stock before write-offs occur.
- **Technical Perspective**:
  - `inventory_lot` is created atomically during PO line receiving (`ReceivePurchaseOrderLineHandler`). Medical products (`item_class = 'medical_product'`) require a non-null `expiry_date`.
  - Scheduled worker `lot_expiry_scan` queries lots with positive derived ledger on-hand whose `expiry_date` falls within `[as_of, as_of + within_days]`, writing deduplicated alerts to `lot_expiry_alert` and execution logs to `scheduled_job_run`.

### 2.7 Ledger & Stock (`domain/ledger`, `routers/ledger.py`, `routers/stock.py`)

- **Business Perspective**: Acts as the immutable financial and physical sub-ledger for all stock movements (`receipt`, `consumption`, `waste`, `transfer_in`, `transfer_out`, `adjustment`).
- **Technical Perspective**:
  - `input_transaction` is protected by `BEFORE UPDATE` and `BEFORE DELETE` database triggers. Mistakes are reversed via `CorrectLedgerEntryHandler`, which inserts a new `adjustment` entry linked via `corrects_transaction_id` that negates the original signed quantity.
  - `ConsumeInventoryHandler` acquires `FOR UPDATE` row locks on candidate lots for `(tenant_id, item_id, bin_id)`, orders lots by `expiry_date ASC NULLS LAST, received_at ASC` (FEFO), and writes negative `consumption` legs atomically.
  - `/v1/stock` (`QueryStockHandler`) computes `stock_on_hand` and multi-product `bin_contents` via `SUM(input_transaction.quantity)` with optional `as_of` point-in-time filtering and p95 latency instrumentation.

### 2.8 Stock Transfers (`domain/transfers`, `routers/transfers.py`)

- **Business Perspective**: Moves physical lots between bins/barns while guaranteeing stock is never lost in transit or double-counted.
- **Technical Perspective**:
  - `stock_transfer` follows the state machine `initiated → completed | cancelled`.
  - Completing a transfer runs in one Unit of Work, inserting paired `transfer_out` (negative at source bin) and `transfer_in` (positive at destination bin) ledger rows verified by a deferred database trigger, relocating `inventory_lot.bin_id`, and emitting a `stock_transfer.completed` outbox event.

### 2.9 Physical Counts (`domain/counts`, `routers/counts.py`)

- **Business Perspective**: Reconciles book stock against physical bin inspections, requiring an explicit reason code and `approver` sign-off before posting variance adjustments to the ledger.
- **Technical Perspective**:
  - `open_inventory_count` snapshots expected quantities; `adjust_inventory_count_line` validates non-zero variance, reason code, and site-scoped `approver` grant before writing signed `adjustment` ledger entries and locking the closed count against further edits (**Invariant 8**).

### 2.10 Replenishment (`domain/replenishment`, `routers/replenishment.py`)

- **Business Perspective**: Automates reorder detection using demand, lead time, and safety stock while keeping purchasing decisions under human control.
- **Technical Perspective**:
  - `stock_policy` stores `average_daily_demand`, `lead_time_days`, and `safety_stock` per `(tenant, item, bin)`. Reorder point is derived dynamically as `demand × lead_time_days + safety_stock` (**Invariant 9**).
  - Hourly worker `reorder_policy_eval` creates at most one `draft` `replenishment_request` per policy (enforced by a partial unique index). Approval/rejection requires optimistic locking (`expected_version`, raising `409 STALE_VERSION` on conflict), and dispatch requires site-scoped `inventory_manager` role (`403 DISPATCH_NOT_APPROVED` if unapproved).

### 2.11 Veterinary Compliance & VFD (`domain/compliance`, `routers/compliance.py`)

- **Business Perspective**: Enforces regulatory compliance for medicated feed and regulated veterinary products: valid Veterinary Feed Directive (VFD) authorization at treatment time, strict dose-limit caps per `animal_group`, and live meat/slaughter withdrawal clearance dates.
- **Technical Perspective**:
  - `vfd` rows are immutable versioned records under `(authorization_code, version)`; amendments insert a new version, and revocation sets `revoked_at` once without altering `valid_from`/`valid_to` (**DEC-7**).
  - When `medical_product.requires_vfd = true`, consumption requires an explicit `vfd_id` (**DEC-1**), locks the `vfd` row `FOR UPDATE`, verifies `already_consumed + requested <= dose_limit` (**DEC-3**) and UoM match (`DOSE_UOM_MISMATCH`), and stamps `vfd_id`, `vfd_version`, and `animal_group_id` on every ledger leg.
  - `GET /v1/compliance/animal-groups/{id}/withdrawal-clearance` computes clearance live from consumption ledger facts + `medical_product.withdrawal_days` in `site.timezone`.

### 2.12 Idempotency & Transactional Outbox (`presentation/api/idempotency.py`, `infrastructure/persistence/repositories/outbox.py`)

- **Business Perspective**: Prevents duplicate financial/stock entries over unreliable farm network connections and provides reliable event delivery to downstream consumers.
- **Technical Perspective**:
  - State-changing `POST`/`PUT`/`DELETE` endpoints require an `Idempotency-Key` header, coordinated via a PostgreSQL transaction advisory lock and committed in the same Unit of Work as the domain mutation.
  - Domain writes append pending rows to `outbox_event` (`consume`, `receive`, `stock_transfer.completed`, `insights.exported`, etc.), which `infrastructure.workers.outbox_relay` polls and publishes with at-least-once delivery semantics.

---

## 3. Deep-Dive: Reporting & Management Insights (Dashboard) Module

The **Reporting / Management Insights** module (`domain/insights/`, `application/use_cases/insights_*.py`, `presentation/api/routers/insights*.py`, `presentation/api/routers/consumption_tracking.py`, and `modules/frontend/src/app/(app)/insights/`) is the analytical heart of Piggies and the primary data source for the **Finance Model**.

### 3.1 Core Architectural Principles of Insights

1. **Zero Stored Aggregations**: Every KPI, time series, spend delta, days-of-cover figure, price variance, and inventory turnover ratio is computed at request time directly from `input_transaction`, `purchase_order`, `purchase_order_line`, `purchase_order_line_receipt`, and `inventory_lot`.
2. **Strict Multi-Currency Integrity**:
   - Ledger receipt costs remain in the ISO-4217 currency recorded at receipt (`MoneyResponse = {currency: str, amount: Decimal}`).
   - Currencies are **never** summed together in primary KPI arrays (`list[MoneyResponse]` or `list[MoneyDeltaResponse]`).
   - When a tenant configures a `reporting_currency` and append-only `FxRateQuote` table (`/v1/insights/fx`), `OverviewInsightsResponse.reported` (`ReportedMoneyResponse`) provides a read-time converted summary using the latest quote on or before each movement's `receipt_on` date (`domain/insights/fx.py`), explicitly listing any `unconverted` source currencies that lacked an effective rate.
3. **Permission-Gated Cost Visibility (`exclude_none`)**:
   - Reading Insights requires `insights.view`.
   - Viewing monetary values requires `insights.cost.view`. When a caller lacks `insights.cost.view`, money fields are set to `None` and stripped from the JSON payload via `response_model_exclude_none=True` (never replaced with `0`), and `meta.cost_visible` is set to `false`.
   - Exporting CSVs or triggering programmatic bulk exports requires `insights.export` and emits an `insights.exported` event to `outbox_event`.
4. **Layered Horizon & Data Scoping (`domain/insights/scope.py`)**:
   - Outer boundary: PostgreSQL RLS (`tenant_id`).
   - Per-user `ScopeMode`:
     - `inherit_grants`: Reads only sites where the user holds live role grants.
     - `restricted`: Narrows grant-derived sites using admin-configured `ScopeRule` filters across 7 dimensions (`site`, `barn`, `item`, `item_class`, `reference_product`, `supplier`, `production_stage`). Rules within a dimension are `OR`-ed; rules across dimensions are `AND`-ed.
     - `tenant`: Full organization visibility (assigned by a tenant administrator to Directors or Finance service accounts).

### 3.2 Complete Endpoint Inventory & Business/Technical Mapping

| Endpoint                                       | Method               | Permission Gate                                      | Business Purpose                                                                                                                                                                                                                                                    | Primary Response Schema              |
| :--------------------------------------------- | :------------------- | :--------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | :----------------------------------- |
| `/v1/insights/overview`                        | `GET`                | `insights.view` (+ `insights.cost.view` for money)   | Executive dashboard: received spend, consumed cost, excess stock value, waste cost/rate, expiring lot value, inventory turnover, FX-converted `reported` totals, top overbought/at-risk places, and PO-to-usage comparisons.                                        | `OverviewInsightsResponse`           |
| `/v1/insights/stock`                           | `GET`                | `insights.view` (+ `insights.cost.view` for money)   | Working capital & stock health: total inventory value, days of cover (`ok`, `at_risk`, `excess`, `stock_out`, `no_recent_use`), excess valuation, and received-vs-consumed flow ratios per item/site/barn.                                                          | `StockInsightsResponse`              |
| `/v1/insights/purchasing`                      | `GET`                | `insights.view` + `insights.cost.view` (cost-only)   | Procurement financial analysis: committed PO spend vs. received spend, Purchase Price Variance (`ppv` against `ppv_tolerance_pct`), supplier weighted-average price series, `best_prices` savings opportunities, and bought-ahead line comparisons (`comparisons`). | `PurchasingInsightsResponse`         |
| `/v1/insights/purchasing/monthly`              | `GET`                | `insights.view` + `insights.cost.view` (cost-only)   | Calendar-month purchasing matrix per registered catalog item (`months` × `products`), preserving both base catalog `quantity_uom` and line-level purchase UoMs.                                                                                                     | `MonthlyPurchasingResponse`          |
| `/v1/insights/waste`                           | `GET`                | `insights.view` (+ `insights.cost.view` for money)   | Shrinkage & loss analysis: waste movements, quantities, and cost grouped by reason code and dimension, plus waste rate % vs. configured target %.                                                                                                                   | `WasteInsightsResponse`              |
| `/v1/insights/expiry`                          | `GET`                | `insights.view` (+ `insights.cost.view` for money)   | Lot write-off risk: on-hand lots bucketed by days until expiry (`up_to_days`), already-expired stock still on hand (`expired`), and lot-level financial exposure.                                                                                                   | `ExpiryInsightsResponse`             |
| `/v1/consumption-tracking`                     | `GET`                | `insights.view` or `ROLE_DISPATCH` / `ROLE_APPROVER` | Balance & anomaly tracking (`/insights/balance`): compares current vs. trailing window (`week`, `month`, `quarter`, `half_year`, `year`) for consumption and purchasing against statistical/rule bands (`baseline`, `lower`, `upper`).                              | `ConsumptionTrackingListResponse`    |
| `/v1/insights/{view}/export`                   | `GET`                | `insights.export`                                    | Deterministic CSV export for `overview`, `stock`, `waste`, `purchasing`, `purchasing/monthly`, and `expiry`; writes `insights.exported` to `outbox_event`.                                                                                                          | `CsvFile`                            |
| `/v1/insights/fx` (`/policy`, `/rates`)        | `GET`, `PUT`, `POST` | `insights.configure` (writes)                        | Reads/sets the tenant's `reporting_currency` and appends immutable daily FX rate quotes (`FxRateQuote`).                                                                                                                                                            | `FxPolicyResponse`, `FxRateResponse` |
| `/v1/insights/settings` (`/export`, `/import`) | `GET`, `PUT`, `POST` | `insights.configure`                                 | Manages hierarchical threshold overrides (`min_days`, `max_days`, `waste_target_pct`, `ppv_tolerance_pct`, `expiry_buckets`) at `system → tenant → site → item_class → item` levels.                                                                                | `SettingsResponse`, `TemplateFile`   |

### 3.3 Shared Query Contract (`InsightsReadCommand`)

All six `/v1/insights/*` analytical endpoints accept a unified query parameter set (`presentation/api/routers/insights.py`):

- **Dimension Filters** (repeatable multi-value parameters): `site_id`, `barn_id`, `item_id`, `item_class` (`feed_ingredient`, `medical_product`, `supply`), `reference_product_id`, `supplier_id`, `stage_id`.
- **Currency Filter**: `currency` (ISO-4217 3-letter code; filters money KPIs to a single currency).
- **Date Window**: `from` (`from_date`, ISO `YYYY-MM-DD`) and `to` (`to_date`, ISO `YYYY-MM-DD`). Automatically computes the equal-length preceding comparison window (`previous_start`, `previous_end`) returned in `meta`.
- **Aggregation & Bucketing**:
  - `group_by`: `none` | `site` | `barn` | `item` | `item_class` | `reference_product` | `supplier` | `stage` | `reason`
  - `bucket`: `day` | `week` | `month` (controls time-series granularity in `series`)
  - `limit`: `1..500` (default `50`)
- **What-If Cover Scenario Parameters** (ephemeral per-request overrides, never persisted):
  - `cover_min_days`: integer override for at-risk threshold
  - `cover_max_days`: integer override for excess threshold
  - `cover_basis`: `trailing_days` | `tracking_window` | `stock_policy`

### 3.4 Exact Domain Formulas (`domain/insights/kpi.py`, `turnover.py`, `fx.py`)

The Finance model must align its internal expectations with Piggies' exact domain arithmetic:

1. **Average Daily Demand & Days of Cover**:
   $$\text{Daily Demand} = \begin{cases} \frac{\text{Consumed Quantity}}{\text{Basis Days}} & \text{if Basis Days} > 0 \\ 0 & \text{otherwise} \end{cases}$$
   $$\text{Days of Cover} = \begin{cases} \text{None} & \text{if Daily Demand} \le 0 \text{ (status: \texttt{no\_recent\_use})} \\ 0 & \text{if On Hand} \le 0 \text{ (status: \texttt{stock\_out})} \\ \frac{\max(\text{On Hand}, 0)}{\text{Daily Demand}} & \text{otherwise} \end{cases}$$

   - **Cover Classification (`assess_cover`)**:
     - `at_risk`: $\text{Days of Cover} < \text{min\_days}$
     - `excess`: $\text{Days of Cover} > \text{max\_days}$, where:
       $$\text{Excess Quantity} = \max\left(\text{On Hand} - (\text{max\_days} \times \text{Daily Demand}),\, 0\right)$$
       $$\text{Excess Value} = \text{Inventory Value} \times \frac{\text{Excess Quantity}}{\text{On Hand}}$$
     - `ok`: $\text{min\_days} \le \text{Days of Cover} \le \text{max\_days}$

2. **Waste Rate (`waste_rate`)**:
   $$\text{Waste Rate (\%)} = \frac{\text{Waste Cost}}{\text{Consumed Cost} + \text{Waste Cost}} \times 100$$
   _(Returns `None` when $\text{Consumed Cost} + \text{Waste Cost} < \text{min\_cost}$ to prevent low-volume noise)._

3. **Purchase Price Variance (`PpvGroupResponse`)**:

   - Compares actual receipt cost (`purchase_order_line_receipt.unit_cost`) against ordered PO line cost (`purchase_order_line.unit_cost`) for received quantities:
     $$\text{Variance} = \text{Received Amount} - \text{Ordered Amount}, \quad \text{Variance (\%)} = \frac{\text{Variance}}{\text{Ordered Amount}} \times 100$$
   - Flagged (`flagged = true`) when $|\text{Variance (\%)}| > \text{ppv\_tolerance\_pct}$.

4. **Bought-Ahead / Purchase Comparison (`PurchaseComparisonResponse`)**:

   - Traces every `purchase_order_line` through the `inventory_lot` rows created at receipt to downstream ledger `consumption`, `waste`, and remaining `on_hand_qty`, flagging `overbuy`, `over_cost`, and quantifiable `opportunity_value`.

5. **Inventory Turnover (`turnover.py`)**:
   - Evaluates up to 12 month-end sample dates (plus `end` date) inside `[start, end]`:
     $$\text{Turnover Ratio}_{c} = \frac{\text{Consumed Cost}_{c}}{\frac{1}{N}\sum_{i=1}^{N} \text{Period-End Inventory Value}_{c, i}}$$
   - Benchmarked against `benchmark_low = 6` and `benchmark_high = 12` (quantized to `0.000001`).

---

## 4. Finance Model Integration Specification (JSON / BSON Channel)

To programmatically feed a **Finance-specific analytical/forecasting model** from the Piggies Reporting module without loss of monetary precision or tenant isolation, this section defines the canonical **JSON and BSON communication channel**.

### 4.1 Integration Architecture & Transport Patterns

```mermaid
sequenceDiagram
    autonumber
    participant Admin as Tenant Admin
    participant API as Piggies FastAPI (/v1/*)
    participant DB as PostgreSQL (RLS + Outbox)
    participant Collector as Finance Ingestion Collector
    participant Finance as Finance Model Engine

    Admin->>API: POST /v1/authorization/api-tokens (Finance Service User)
    API-->>Admin: Bearer Token (grants: insights.view, insights.cost.view, insights.export)
    Admin->>API: PUT /v1/insights/scope/{user_id} (mode="tenant")

    loop Scheduled Window or Outbox Trigger
        Collector->>API: GET /v1/insights/overview?from=...&to=...&bucket=month
        Collector->>API: GET /v1/insights/purchasing?from=...&to=...&group_by=supplier
        Collector->>API: GET /v1/insights/stock?group_by=site&limit=500
        Collector->>API: GET /v1/insights/waste?from=...&to=...&group_by=reason
        Collector->>API: GET /v1/insights/expiry?limit=500
        Collector->>API: GET /v1/insights/fx
        API->>DB: Read-time derivation (SET LOCAL ROLE piggies_app; app.tenant_id)
        DB-->>API: Derived Decimal KPIs & Ledger Slices
        API-->>Collector: JSON (Decimal strings)
        Collector->>Collector: Validate & Pack into FinanceInputEnvelope (JSON or BSON Decimal128)
        Collector->>Finance: Publish FinanceInputEnvelope (.json / .bson)
    end
```

#### Authentication & Authorization Provisioning

1. Create a dedicated read-only service user in the target tenant assigned a role holding:
   - `insights.view` (access to `/v1/insights/*`)
   - `insights.cost.view` (ensures `meta.cost_visible == true` so all `MoneyResponse` and unit cost fields are populated)
   - `insights.export` (optional, if audit-logged CSV snapshots are also pulled)
2. Set the service user's Insights scope to `tenant` via `PUT /v1/insights/scope/{user_id}` (`{"mode": "tenant", "rules": [], "expected_version": ...}`).
3. Issue a long-lived API Access Token via `POST /v1/authorization/api-tokens` with an `Idempotency-Key` header and pass it as `Authorization: Bearer <secret>`.

### 4.2 JSON vs. BSON Type Mapping Rules (Zero Float Drift)

Financial models must **never** parse monetary amounts, unit costs, or inventory quantities as IEEE-754 64-bit floats (`double`).

| Domain / Pydantic Type                                 | JSON Representation (`application/json`)               | BSON Representation (`application/bson`)             | Notes & Constraints                                                                                        |
| :----------------------------------------------------- | :----------------------------------------------------- | :--------------------------------------------------- | :--------------------------------------------------------------------------------------------------------- |
| `Decimal` (Money, Cost, Qty, Rate, Ratio)              | `string` (e.g., `"14520.500000"`)                      | `bson.Decimal128` (IEEE 754-2008 128-bit decimal)    | Preserves exact base-10 arithmetic up to 34 significant digits.                                            |
| `UUID` (`tenant_id`, `site_id`, `item_id`, `lot_id`)   | `string` (RFC 4122 hyphenated)                         | `bson.Binary` (UUID subtype `0x04`)                  | Standard `uuid.UUID` binary encoding in BSON.                                                              |
| `datetime` (`as_of`, `generated_at`)                   | `string` (ISO-8601 UTC, e.g. `"2026-11-15T15:00:00Z"`) | `bson.datetime` (UTC int64 epoch milliseconds)       | Always timezone-aware UTC.                                                                                 |
| `date` (`start`, `end`, `bucket_start`, `expiry_date`) | `string` (`"YYYY-MM-DD"`)                              | `string` (`"YYYY-MM-DD"`) or UTC midnight `datetime` | Keep `"YYYY-MM-DD"` in BSON when calendar-day semantics (farm-local date) must not shift across timezones. |
| `Currency`                                             | `string` (`"USD"`, `"COP"`, `"EUR"`)                   | `string` (3-char uppercase ISO-4217)                 | Never aggregate across distinct currency codes unless using `fx_policy` rate table.                        |

### 4.3 Canonical Finance Input Envelope Schema

The Finance Ingestion Collector aggregates the 6 Insights endpoints into a single self-describing document (`FinanceInputEnvelope`) transferable over JSON or BSON:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "PiggiesFinanceInputEnvelope",
  "type": "object",
  "required": [
    "schema_version",
    "envelope_id",
    "generated_at",
    "tenant_id",
    "window",
    "fx_context",
    "overview_kpis",
    "procurement_feed",
    "working_capital_feed",
    "shrinkage_waste_feed",
    "expiry_exposure_feed"
  ],
  "properties": {
    "schema_version": { "type": "string", "const": "1.0.0" },
    "envelope_id": { "type": "string", "format": "uuid" },
    "generated_at": { "type": "string", "format": "date-time" },
    "tenant_id": { "type": "string", "format": "uuid" },
    "window": {
      "type": "object",
      "required": [
        "as_of",
        "start",
        "end",
        "previous_start",
        "previous_end",
        "bucket",
        "cost_visible"
      ],
      "properties": {
        "as_of": { "type": "string", "format": "date-time" },
        "start": { "type": "string", "format": "date" },
        "end": { "type": "string", "format": "date" },
        "previous_start": { "type": "string", "format": "date" },
        "previous_end": { "type": "string", "format": "date" },
        "bucket": { "type": "string", "enum": ["day", "week", "month"] },
        "cost_visible": { "type": "boolean", "const": true }
      }
    },
    "fx_context": {
      "type": "object",
      "required": ["reporting_currency", "version", "rates"],
      "properties": {
        "reporting_currency": {
          "type": ["string", "null"],
          "pattern": "^[A-Z]{3}$"
        },
        "version": { "type": "integer" },
        "rates": {
          "type": "array",
          "items": {
            "type": "object",
            "required": [
              "from_currency",
              "to_currency",
              "rate",
              "effective_on"
            ],
            "properties": {
              "from_currency": { "type": "string", "pattern": "^[A-Z]{3}$" },
              "to_currency": { "type": "string", "pattern": "^[A-Z]{3}$" },
              "rate": {
                "type": "string",
                "description": "Decimal string in JSON; Decimal128 in BSON"
              },
              "effective_on": { "type": "string", "format": "date" }
            }
          }
        }
      }
    },
    "overview_kpis": {
      "description": "Direct projection of OverviewInsightsResponse (/v1/insights/overview)",
      "type": "object"
    },
    "procurement_feed": {
      "description": "Direct projection of PurchasingInsightsResponse (/v1/insights/purchasing) + MonthlyPurchasingResponse (/v1/insights/purchasing/monthly)",
      "type": "object"
    },
    "working_capital_feed": {
      "description": "Direct projection of StockInsightsResponse (/v1/insights/stock)",
      "type": "object"
    },
    "shrinkage_waste_feed": {
      "description": "Direct projection of WasteInsightsResponse (/v1/insights/waste)",
      "type": "object"
    },
    "expiry_exposure_feed": {
      "description": "Direct projection of ExpiryInsightsResponse (/v1/insights/expiry)",
      "type": "object"
    }
  }
}
```

### 4.4 Sample Concrete Payload (JSON Wire Format)

```json
{
  "schema_version": "1.0.0",
  "envelope_id": "9b2f4c82-5319-4c8e-9a4b-7126e32f0109",
  "generated_at": "2026-11-15T15:30:00Z",
  "tenant_id": "11111111-2222-3333-4444-555555555555",
  "window": {
    "as_of": "2026-11-15T15:30:00Z",
    "start": "2026-10-01",
    "end": "2026-10-31",
    "previous_start": "2026-08-31",
    "previous_end": "2026-09-30",
    "bucket": "week",
    "cost_visible": true
  },
  "fx_context": {
    "reporting_currency": "USD",
    "version": 4,
    "rates": [
      {
        "id": "a01bc234-d567-4e89-9012-3456789abcde",
        "from_currency": "COP",
        "to_currency": "USD",
        "rate": "0.000240",
        "effective_on": "2026-10-01"
      }
    ]
  },
  "overview_kpis": {
    "received": {
      "movements": 42,
      "money": [
        {
          "currency": "USD",
          "amount": "84500.00",
          "previous": "79200.00",
          "change_pct": "6.691919"
        }
      ]
    },
    "consumed": {
      "movements": 318,
      "money": [
        {
          "currency": "USD",
          "amount": "76120.50",
          "previous": "74800.00",
          "change_pct": "1.765374"
        }
      ]
    },
    "excess": {
      "places": 3,
      "at_risk_places": 2,
      "stock_out_places": 1,
      "value": [{ "currency": "USD", "amount": "12400.00" }]
    },
    "turnover": [
      {
        "currency": "USD",
        "ratio": "8.420115",
        "samples": 2,
        "benchmark_low": "6",
        "benchmark_high": "12"
      }
    ],
    "reported": {
      "currency": "USD",
      "received": { "amount": "89420.000000", "unconverted": [] },
      "consumed": { "amount": "80110.250000", "unconverted": [] },
      "waste": { "amount": "1420.000000", "unconverted": [] }
    }
  },
  "procurement_feed": {
    "ppv_tolerance_pct": "5.00",
    "ppv": [
      {
        "group": {
          "key": "sup-01",
          "code": "SUP-VET-01",
          "name": "AgroVet Labs"
        },
        "currency": "USD",
        "ordered_amount": "20000.00",
        "received_amount": "21500.00",
        "variance": "1500.00",
        "variance_pct": "7.500000",
        "flagged": true,
        "receipts": 6
      }
    ],
    "best_prices": [
      {
        "item_id": "22222222-3333-4444-5555-666666666666",
        "item_code": "MED-AMOX-50",
        "item_name": "Amoxicillin 50% Soluble",
        "quantity_uom": "KG",
        "currency": "USD",
        "best_supplier": {
          "key": "sup-02",
          "code": "SUP-PHARMA-02",
          "name": "BioSwine Health"
        },
        "best_cost": "42.00",
        "average_cost": "46.50",
        "suppliers": 3,
        "potential_saving": "1350.00"
      }
    ],
    "comparisons": [
      {
        "line_id": "33333333-4444-5555-6666-777777777777",
        "purchase_order_id": "44444444-5555-6666-7777-888888888888",
        "po_number": "PO-2026-0194",
        "line_number": 1,
        "item_id": "22222222-3333-4444-5555-666666666666",
        "item_code": "MED-AMOX-50",
        "item_name": "Amoxicillin 50% Soluble",
        "quantity_uom": "KG",
        "site_id": "55555555-6666-7777-8888-999999999999",
        "site_code": "SITE-NORTH",
        "supplier_code": "SUP-VET-01",
        "supplier_name": "AgroVet Labs",
        "ordered_qty": "300.00",
        "received_qty": "300.00",
        "consumed_qty": "110.00",
        "wasted_qty": "15.00",
        "on_hand_qty": "175.00",
        "ordered_unit_cost": "45.00",
        "received_unit_cost": "48.00",
        "currency": "USD",
        "overbuy": true,
        "over_cost": true,
        "opportunities": ["overbuy", "over_cost"],
        "opportunity_value": [{ "currency": "USD", "amount": "5400.00" }],
        "movements": 14,
        "use_status": "partial"
      }
    ]
  },
  "working_capital_feed": {
    "inventory_value": [{ "currency": "USD", "amount": "142800.00" }],
    "excess_value": [{ "currency": "USD", "amount": "12400.00" }],
    "places": 48,
    "rows": [
      {
        "place": {
          "item_id": "22222222-3333-4444-5555-666666666666",
          "item_code": "MED-AMOX-50",
          "item_name": "Amoxicillin 50% Soluble",
          "item_class": "medical_product",
          "quantity_uom": "KG",
          "site_id": "55555555-6666-7777-8888-999999999999",
          "site_code": "SITE-NORTH",
          "site_name": "North Breeding Farm",
          "barn_id": "66666666-7777-8888-9999-000000000000",
          "barn_code": "BARN-F1",
          "barn_name": "Farrowing Barn 1",
          "stage_id": "77777777-8888-9999-0000-111111111111",
          "stage_code": "FARROW",
          "stage_name": "Farrowing"
        },
        "on_hand": "175.00",
        "daily_demand": "2.50",
        "cover_days": "70.00",
        "status": "excess",
        "excess_quantity": "100.00",
        "trailing_days": 30,
        "min_days": "7",
        "max_days": "30",
        "min_level": "item_class",
        "max_level": "tenant",
        "demand_basis": "trailing_days",
        "basis_level": "tenant",
        "value": [{ "currency": "USD", "amount": "8400.00" }],
        "excess_value": [{ "currency": "USD", "amount": "4800.00" }]
      }
    ]
  },
  "shrinkage_waste_feed": {
    "movements": 9,
    "total": [
      {
        "currency": "USD",
        "amount": "1420.00",
        "previous": "980.00",
        "change_pct": "44.897959"
      }
    ],
    "rates": [
      {
        "currency": "USD",
        "rate_pct": "1.831301",
        "target_pct": "1.50",
        "target_level": "tenant",
        "above_target": true
      }
    ]
  },
  "expiry_exposure_feed": {
    "buckets": [
      {
        "up_to_days": 30,
        "lots": 4,
        "money": [{ "currency": "USD", "amount": "3150.00" }]
      },
      {
        "up_to_days": 60,
        "lots": 7,
        "money": [{ "currency": "USD", "amount": "6800.00" }]
      }
    ],
    "expired": {
      "lots": 1,
      "money": [{ "currency": "USD", "amount": "450.00" }]
    },
    "no_expiry_lots": 19,
    "lot_count": 12
  }
}
```

### 4.5 Reference Producer Implementation (Python JSON + BSON Serializer)

Below is the reference producer script that queries `/v1/insights/*`, enforces `meta.cost_visible == True`, and serializes the resulting payload into both lossless **JSON** and **BSON (`Decimal128`)** for the Finance model:

```python
"""Programmatic producer for the Piggies -> Finance Model JSON/BSON channel."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4
import urllib.request
import urllib.parse

# When pymongo/bson is installed, converts Decimal strings to native BSON Decimal128:
try:
    import bson
    from bson.codec_options import CodecOptions
    from bson.decimal128 import Decimal128

    HAS_BSON = True
except ImportError:
    HAS_BSON = False


DECIMAL_KEYS: frozenset[str] = frozenset(
    {
        "amount",
        "previous",
        "change_pct",
        "on_hand",
        "daily_demand",
        "cover_days",
        "excess_quantity",
        "min_days",
        "max_days",
        "quantity",
        "rate_pct",
        "target_pct",
        "received",
        "consumed",
        "ratio",
        "variance",
        "ordered_amount",
        "received_amount",
        "variance_pct",
        "average_cost",
        "best_cost",
        "potential_saving",
        "ordered_qty",
        "received_qty",
        "consumed_qty",
        "wasted_qty",
        "on_hand_qty",
        "ordered_unit_cost",
        "received_unit_cost",
        "ppv_tolerance_pct",
        "benchmark_low",
        "benchmark_high",
        "rate",
    }
)


def _fetch_json(base_url: str, token: str, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    query = f"?{urllib.parse.urlencode(params)}" if params else ""
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}{query}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _to_bson_compatible(node: Any) -> Any:
    """Recursively convert numeric/decimal strings under known financial keys into BSON Decimal128."""
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for k, v in node.items():
            if k in DECIMAL_KEYS and v is not None and not isinstance(v, (dict, list)):
                out[k] = Decimal128(Decimal(str(v))) if HAS_BSON else str(Decimal(str(v)))
            else:
                out[k] = _to_bson_compatible(v)
        return out
    if isinstance(node, list):
        return [_to_bson_compatible(item) for item in node]
    return node


def build_finance_envelope(
    *,
    base_url: str,
    api_token: str,
    tenant_id: UUID,
    start: date,
    end: date,
    bucket: str = "week",
) -> dict[str, Any]:
    common = {"from": start.isoformat(), "to": end.isoformat(), "bucket": bucket, "limit": "500"}

    overview = _fetch_json(base_url, api_token, "/v1/insights/overview", common)
    if not overview.get("meta", {}).get("cost_visible", False):
        raise PermissionError("Finance channel requires insights.cost.view (meta.cost_visible is False).")

    purchasing = _fetch_json(base_url, api_token, "/v1/insights/purchasing", {**common, "group_by": "supplier"})
    monthly = _fetch_json(base_url, api_token, "/v1/insights/purchasing/monthly", common)
    stock = _fetch_json(base_url, api_token, "/v1/insights/stock", {**common, "group_by": "site"})
    waste = _fetch_json(base_url, api_token, "/v1/insights/waste", {**common, "group_by": "reason"})
    expiry = _fetch_json(base_url, api_token, "/v1/insights/expiry", common)
    fx = _fetch_json(base_url, api_token, "/v1/insights/fx")

    meta = overview["meta"]
    return {
        "schema_version": "1.0.0",
        "envelope_id": str(uuid4()),
        "generated_at": datetime.now(UTC).isoformat(),
        "tenant_id": str(tenant_id),
        "window": {
            "as_of": meta["as_of"],
            "start": meta["start"],
            "end": meta["end"],
            "previous_start": meta["previous_start"],
            "previous_end": meta["previous_end"],
            "bucket": bucket,
            "cost_visible": meta["cost_visible"],
        },
        "fx_context": fx,
        "overview_kpis": overview,
        "procurement_feed": {
            "purchasing": purchasing,
            "monthly_matrix": monthly,
        },
        "working_capital_feed": stock,
        "shrinkage_waste_feed": waste,
        "expiry_exposure_feed": expiry,
    }


def export_envelope(envelope: dict[str, Any], output_dir: Path) -> tuple[Path, Path | None]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"finance_input_{envelope['window']['start']}_{envelope['window']['end']}"
    json_path = output_dir / f"{stem}.json"
    json_path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")

    bson_path: Path | None = None
    if HAS_BSON:
        bson_path = output_dir / f"{stem}.bson"
        bson_doc = _to_bson_compatible(envelope)
        bson_path.write_bytes(bson.encode(bson_doc, codec_options=CodecOptions(uuid_representation=4)))
    return json_path, bson_path
```

---

## 5. Google Drive Upload Workflow

Because this local environment does not have an authenticated Google Drive CLI (`rclone`, `gdrive`, or `gcloud` OAuth token) or Google Drive MCP server configured, you can upload this specification (`docs/piggies-platform-and-finance-reporting-spec.md`) directly to Google Drive using either of the following standard commands once authenticated:

### Option A: Using `rclone` (Recommended for CLI automation)

```bash
# 1. Configure your Google Drive remote once (opens browser OAuth flow):
rclone config create gdrive drive scope=drive.file

# 2. Upload the Markdown specification (or convert to DOCX via pandoc first):
rclone copy docs/piggies-platform-and-finance-reporting-spec.md gdrive:Piggies-Architecture-Specs/
```

### Option B: Using Google Drive REST API v3 (`curl` with an OAuth2 Bearer Token)

```bash
# Upload as a native Google Doc (automatically converts Markdown/text into Google Docs format):
curl -X POST "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart" \
  -H "Authorization: Bearer ${GDRIVE_ACCESS_TOKEN}" \
  -F 'metadata={"name": "Piggies Platform & Finance Reporting Specification", "mimeType": "application/vnd.google-apps.document"};type=application/json;charset=UTF-8' \
  -F "file=@docs/piggies-platform-and-finance-reporting-spec.md;type=text/markdown"
```
