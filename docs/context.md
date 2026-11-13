# VetPharma Track — Context

## Purpose

VetPharma Track is a standalone, multi-tenant inventory system for supplies used throughout pig breeding and grow-finish operations:

`gilt intake → farrow → wean → grow-finish → load`

It provides traceable control of feed, medications, vaccines, and general consumables across those stages. The system of record is an immutable stock-movement ledger, not a mutable balance.

## Scope

In scope:

- Catalog management for feed ingredients, medical products, vaccines, and supplies.
- Supplier purchasing, partial receipts, inventory lots, and receipt-time valuation.
- Receipt Intelligence intake drafts: original supplier PDFs and review state. Authoritative stock still comes only from a purchase-order receipt. See [receipt-intelligence-strategy.md](receipt-intelligence-strategy.md).
- Location-aware receipts, consumption, waste, transfers, and physical counts.
- FEFO lot allocation and expiry monitoring.
- Replenishment policies with mandatory human approval.
- Veterinary Feed Directive (VFD) authorization, dose limits, and withdrawal-period evidence.
- Derived stock, bin-content, inventory-value, shrinkage, and count-variance views.
- Tenant-owned identity, roles, and the site-to-bin location hierarchy.

Not in the initial scope:

- User-interface implementation.
- Carrier integrations.
- Machine-learning forecasting.
- Animal electronic health records.
- Microservice decomposition; bounded contexts begin as modules.
- Redis or a message broker until measured demand justifies them. PostgreSQL may initially provide idempotency and an outbox relay.

## Actors

- **Barn staff:** record receipts, consumption, waste, transfers, and counts.
- **Inventory manager:** manages catalog, suppliers, purchasing, locations, and stock policies.
- **Approver:** approves replenishment and inventory adjustments within assigned farms or sites.
- **Veterinarian/compliance user:** issues or records VFDs and audits treatment and withdrawal evidence.
- **Director:** reads Insights, including money, and cannot change operational data. Permissions are `insights.view` and `insights.cost.view`. A director's horizon is the live site grants narrowed by stored scope: `inherit_grants` (the sites those grants reach), `restricted` (those sites further limited by scope rules), or `tenant` (the whole organization, assigned by a tenant administrator).
- **System worker:** evaluates reorder policies, scans expiries, relays outbox events, and builds read models.

## Bounded Contexts

- **Identity:** tenant, user, role, authentication, and farm/site authorization.
- **Location:** hierarchical site, barn, pen, and bin nodes.
- **Catalog:** inventory items, feed and medical attributes, units, and conversions.
- **Feed mill:** rations, ingredients, produced batches, and bins. A mill batch is not barn inventory.
- **Procurement:** suppliers, purchase orders, lines, partial receiving, and costs.
- **Lots:** supplier lots, expiry, FEFO ordering, and purchase-line traceability.
- **Ledger:** append-only signed stock movements and derived balances.
- **Transfers:** atomic paired stock movements between locations.
- **Counts:** physical counts, variances, approvals, and corrective entries.
- **Replenishment:** stock policies, generated requests, approval, and dispatch.
- **Compliance:** VFD validity, dose accumulation, withdrawal periods, and audit evidence.
- **Reporting:** derived read models and operational KPIs. Insights figures (spend, cover, waste, expiry) are calculated at request time from the ledger, purchase orders, receipts, and lots. They are not stored balances. Money stays grouped by currency.

## Canonical Vocabulary

- **`inventory_item`:** canonical product master. Earlier material may call it `input_product`.
- **`feed_ingredient` / `medical_product`:** one-to-one subtype extensions of an inventory item.
- **`uom_conversion`:** directional from→to unit factor; `item_id` null = universal, non-null = item override (item wins).
- **`ration`:** immutable mill recipe version (`name` + `version` + `target_stage`).
- **`ration_line`:** ingredient inclusion percentage for one ration version; references `feed_ingredient`.
- **`feed_batch`:** immutable mill production fact (`ration` version + mill `lot_code` + produced quantity + `produced_at`). Not barn inventory.
- **`inventory_lot`:** a traceable physical batch created at receipt; it has no stored balance.
- **`input_transaction`:** immutable, signed ledger entry for one stock movement.
- **Stock on hand:** sum of ledger quantities for an item and location, optionally as of a time.
- **FEFO:** first-expiry, first-out lot allocation; equal expiries use oldest receipt first.
- **VFD:** legal authorization connecting a veterinarian, medical item, animal group, validity window, and dose limit.
- **Withdrawal clear date:** latest treatment date plus the product withdrawal period, evaluated across all applicable treatments.
- **Stock policy:** inputs used to derive a reorder point.
- **Replenishment request:** system-generated request that cannot dispatch without explicit approval.
- **Location:** an owned hierarchy of `site → barn → pen → bin`.
- **Tenant:** top-level data-isolation boundary.
- **`supplier`:** tenant-owned external party that sells inventory items.
- **`purchase_order`:** supplier order destined for a site; header receiving status is derived, not stored.
- **`purchase_order_line`:** priced ordered line (`item`, `qty_ordered`, `unit_cost`, `currency`) with optional cancellation.
- **`purchase_order_line_receipt`:** one partial or repeated receipt fact against a PO line; `qty_received` is the sum of receipt quantities.

### Physical tenant ownership (FR-1.1)

Tenant-owned tables use composite primary keys `(tenant_id, id)` and composite foreign keys that include `tenant_id` on every ownership edge. Cross-tenant references fail at the database; `tenant_id` is non-null. Uniqueness that would otherwise be global (for example role code) is scoped by `tenant_id`. Email uniqueness within a tenant is case-insensitive (`lower(email)`). Constraint names follow a shared SQLAlchemy naming convention so Alembic migrations stay aligned with the ORM. Row-level security (NFR-4.1) is enabled with `FORCE` on tenant-owned tables for the `piggies_app` role (`NOBYPASSRLS`): authenticated sessions `SET LOCAL ROLE piggies_app` and set `app.tenant_id` so cross-tenant reads fail closed even when the login role is a superuser. The root `tenant` table is excluded so login can resolve `slug` before the GUC is known.

### Site-to-bin location hierarchy (FR-1.3)

Physical locations are four tenant-owned tables chained by typed parents: `site → barn → pen → bin`. Each node uses PK `(tenant_id, id)`. Child rows reference parents with composite FKs that include `tenant_id`, so a barn/pen/bin cannot attach to a parent in another tenant. Codes are unique within their natural scope (`site` per tenant; `barn` per site; `pen` per barn; `bin` per pen). Bins may store optional capacity as a paired `capacity_quantity` + `capacity_uom` (both null, or both set with quantity > 0). Indexes on `(tenant_id, parent_id)` support hierarchy queries. Farm/site authorization scope is FR-1.4 (site is the farm/site boundary). Bins may hold multiple products concurrently (DEC-6); derived `bin_contents` returns one line per item with positive on-hand.

### Owned JWT authentication (FR-1.2)

The API issues and validates its own signed JWTs (HS256). Password login is email + password, checked against every tenant user with that email before row-level security is applied. `app_user.password_hash` stores an Argon2 hash and stays required. Google and GitHub can authenticate an existing user the same way: the proof returns a short-lived choice ticket, not a session, including when only one tenant matches. The person then selects a tenant or logs out. The session JWT is issued only for the chosen tenant. A social choice links the provider subject on `external_identity` for that tenant only, and only to an `app_user` that already has the verified email and is not bound to a different subject. The same account may be linked in other tenants, one `app_user` each. A tenant admin can create a user with no password so that person signs in only with the linked account. The API does not create users, tenants, or `user_role` rows. Email is not a global identity and is not trusted until the provider marks it verified. GitHub noreply addresses are rejected. Unknown email, wrong password, and no eligible tenant share one invalid-credentials failure. Invalid or expired tokens are rejected. The signing secret loads from `JWT_SECRET_KEY` and fails closed when missing or shorter than 32 characters. A provider is enabled only when its client id, client secret, and exact redirect URI allowlist are all set. Rotation is env-only: update the managed secret and restart (or clear the settings cache); secrets must never appear in source, images, or logs (redacting filter installed at app boot).

### Farm- and site-scoped roles (FR-1.4)

Product language uses “farm/site”; the physical ownership node is `site` (no separate farm table). Every `user_role` assignment is `(tenant_id, user_id, role_id, site_id)` with a composite FK to `site`, so grants cannot cross tenants. Authorization for **approval** (`approver`), **dispatch** (`inventory_manager`), and **ledger writes** (consume, transfer lifecycle, count adjust — also `inventory_manager`) reloads grants from the database (JWT site claims are not authoritative for authz), resolves barn/pen/bin upward to `site` when needed, and rejects cross-scope attempts with HTTP 403. `AuthContext.role_codes` is display-only. Site role grants can be assigned via the authorization API by a caller who already holds `inventory_manager` at that site. Missing or revoked grants fail closed.

### Inventory items and subtype extensions (FR-2.1)

`inventory_item` is the canonical product master (earlier drafts: `input_product`). Each row is tenant-owned with PK `(tenant_id, id)`, scoped unique `code`, required `base_uom`, and `item_class` in `{feed_ingredient, medical_product, supply}`. `item_class` is immutable after create (database trigger); reclassification is deactivate the old row and create a new item. `feed_ingredient` and `medical_product` are 1:1 subtype tables that share `(tenant_id, id)` and pin class via a composite FK on `(tenant_id, id, item_class)`, so a subtype cannot attach to the wrong class or another tenant. Feed/medical masters **must** have their subtype row at commit (deferred constraint triggers); deleting a subtype while the parent remains is rejected. Supply items have no subtype row. Soft-deactivate rules are FR-2.4.

### Regulated medical-product attributes (FR-2.2)

`medical_product` stores product-level regulatory facts used by VFD gating and withdrawal derivation (source ERD): `requires_vfd` (boolean), `withdrawal_days` (integer ≥ 0), `storage_condition` (`ambient` | `refrigerated` | `frozen`), and `controlled_schedule` (nullable free text; blank strings rejected). CHECK constraints reject negative withdrawal days and unknown storage values. Required regulatory columns have no permanent server defaults after migration backfill. VFD-controlled products are selected with `WHERE requires_vfd` from stored rows—no application code-constant product lists. A partial index on `(tenant_id) WHERE requires_vfd` supports that lookup.

### Directional UoM conversions (FR-2.3)

`uom_conversion` stores directional `from_uom` → `to_uom` factors as tenant-owned rows with PK `(tenant_id, id)`. UoM codes are strings matching `inventory_item.base_uom` width (no separate `uom` catalog table in this revision). `item_id` NULL is a **universal** (tenant-wide) factor; a non-null `item_id` is an **item-specific** override for the same pair and always wins at resolution time. Factors are not assumed invertible—store or look up each direction explicitly. CHECKs require non-empty trimmed UoM codes, `from_uom <> to_uom`, and `factor > 0`. Partial unique indexes enforce one universal row and one item-scoped row per `(from_uom, to_uom)` within a tenant. Composite FK `(tenant_id, item_id)` → `inventory_item` applies when `item_id` is set (Postgres MATCH SIMPLE skips the FK for universal rows). Ledger movements will snapshot the factor used at write time so later master changes do not rewrite history (invariant 15; column arrives with FR-4.x).

### Soft-deactivate inventory items (FR-2.4)

Items are never hard-deleted: a `BEFORE DELETE` trigger on `inventory_item` rejects DELETE so ledger and audit history keep a stable product identity. Retirement is `is_active = false` (column from FR-2.1). A partial index on `(tenant_id) WHERE is_active` supports active-list queries. The catalog repository lists active items by default (`include_inactive=False`); `get` and optional include-inactive lists remain available for audit and historical stock. Blocking new movements against inactive items is an application concern for M2.

### Feed rations and versioned ingredient lines (FR-2.5)

`ration` is a tenant-owned mill recipe version with PK `(tenant_id, id)`, unique `(tenant_id, name, version)`, required `target_stage`, and `version >= 1`. Versions are immutable after insert (`BEFORE UPDATE` trigger): recipe changes create a new version row. `ration_line` stores directional inclusion percentages (`pct_inclusion`) for that version; lines are likewise immutable and reference `feed_ingredient` via composite FK `(tenant_id, item_id)`—canonical catalog identity, not barn stock balances. One ingredient may appear once per version. At commit, deferred constraint triggers require `SUM(pct_inclusion) = 100` for every ration (the approved total). Empty versions and under/over totals fail closed. Mill batches that consume a version arrive with FR-2.6; mill production remains distinct from barn inventory (invariant 13).

### Trace mill batches into barn inventory (FR-2.6)

`feed_batch` records what the mill manufactured: composite PK `(tenant_id, id)`, required `ration_id` (composite FK to an immutable ration version), tenant-unique `lot_code` (mill lot identity), `quantity` > 0 with `quantity_uom`, and `produced_at`. Production facts are immutable after insert (`BEFORE UPDATE` trigger). The table has **no** barn `bin`/`location` FK and **no** writable balance column — inventoring a batch into a bin is a later ledger receipt/transfer (FR-4.x / FR-5.x) that may reference the batch without treating mill production as on-hand stock (invariant 13). Indexes on `(tenant_id, ration_id)` and `(tenant_id, produced_at)` support version and time lookups.

### Supplier purchase orders and lines (FR-3.1)

Procurement opens lot traceability. `supplier` is a tenant-owned party with scoped unique `code` and soft-active flag. `purchase_order` is tenant-owned with composite FKs to `supplier` and destination `site` (farm/site boundary; bin-level receiving is FR-3.2), tenant-unique `po_number`, and optional `confirmed_at` (null = draft lifecycle). **No writable header `status` column** — DRAFT/CONFIRMED/PARTIALLY_RECEIVED/FULLY_RECEIVED are derived from `confirmed_at` plus line receipt facts (FR-3.3). `purchase_order_line` stores `line_number` (unique per PO), `item_id` → `inventory_item`, `qty_ordered` > 0, `qty_uom`, `unit_cost` ≥ 0, ISO-4217 `currency` (exactly three uppercase letters), and optional `cancelled_at` for explicit line cancellation. Composite FKs include `tenant_id` so supplier, site, and item references cannot cross tenants.

### Partial and repeated PO-line receipts (FR-3.3)

Agricultural POs routinely short-ship, so receiving is modeled as append-only receipt facts—not a boolean or rewritten `qty_received` column on the line. `purchase_order_line_receipt` is tenant-owned with PK `(tenant_id, id)`, composite FK to `purchase_order_line`, optional `inventory_lot_id` when FR-3.2 receive ran, `quantity` > 0, `qty_uom`, actual `unit_cost` ≥ 0 and ISO-4217 `currency` captured at receipt time, and `received_at`. Line `qty_received` is `SUM(receipt.quantity)`; line receiving status is derived as UNRECEIVED / PARTIALLY_RECEIVED / FULLY_RECEIVED / **OVER_RECEIVED** (or CANCELLED when `cancelled_at` is set). Header status uses `confirmed_at` plus open-line progress: DRAFT → CONFIRMED → PARTIALLY_RECEIVED → FULLY_RECEIVED. Cancelled lines are ignored for header progress; OVER_RECEIVED lines count as complete for header progress. **DEC-4:** over-receipt is allowed as an explicit exception (`OVER_RECEIVED` + `is_over_received` / `over_receipt_quantity`); never silently clamped and never hard-blocked in v1. **DEC-5:** off-PO / unsolicited ledger receipts are disallowed — every `movement_type = receipt` row requires `purchase_order_line_receipt_id`, actual cost/currency, and lot; there is no public direct `/ledger/receipt` endpoint.

### Receive into lots and ledger (FR-3.2)

Receiving is the seam where external goods become barn inventory. `ReceivePurchaseOrderLineHandler` runs in one Unit of Work and atomically creates: (1) `inventory_lot` at a `bin` under the PO destination site (`lot_code`, optional `expiry_date`, `received_at`, PO-line traceability); (2) `purchase_order_line_receipt` with **actual** `unit_cost`/`currency` (not silently copied from the PO line) and `inventory_lot_id`; (3) a positive signed `input_transaction` (`movement_type = receipt`) linked to the lot and receipt. Medical items (`item_class = medical_product`) require `expiry_date`. Injected failure after lot insert rolls back lot, receipt, and ledger. Lots and bins have **no** writable balance columns — on-hand is `SUM(input_transaction.quantity)` (FR-4.1). `input_transaction` is append-only (UPDATE/DELETE triggers; FR-4.3 foundation).

### Derived stock and append-only ledger (FR-4.1 / FR-4.3)

Stock on hand is exclusively `SUM(input_transaction.quantity)` for a tenant/item/bin (optionally `occurred_at <= as_of`). There is no writable balance on lot, bin, or item. Movement types are `receipt`, `consumption`, `waste`, `transfer_in`, `transfer_out`, and `adjustment` with signed-quantity CHECKs. Receipts require lot, actual cost/currency, and PO receipt link; stock-outs (`consumption` / `waste` / `transfer_out`) and `transfer_in` require `lot_id`. Corrections are new `adjustment` inserts via `CorrectLedgerEntryHandler` with `corrects_transaction_id` that fully negate the original quantity — never UPDATE/DELETE. Linked corrections must use `movement_type = adjustment`.

### FEFO consumption (FR-4.2)

`ConsumeInventoryHandler` locks lots for the item/bin (`FOR UPDATE`), derives each lot’s on-hand from ledger rows for that item/bin/lot, allocates demand by earliest `expiry_date` (null last) then oldest `received_at`, and appends one negative `consumption` row per lot slice in a single Unit of Work. Insufficient stock raises `INSUFFICIENT_STOCK` before any write. Concurrent consumers are serialized by lot row locks.

### Stock and bin-content queries (FR-4.4)

`QueryStockHandler` exposes `stock_on_hand` and `bin_contents` from ledger sums with as-of filters and records query duration samples for p95 instrumentation (`InMemoryQueryLatencyRecorder.p95_ms`). HTTP routes under `/v1/stock` return the derived quantities plus duration and process-local p95. **DEC-6:** `bin_contents` is multi-product by design (group by `item_id` with positive on-hand); there is no single-product `bin_current_content` assumption and no redesign required for mixed bins.

### Near-expiry lot scan (FR-4.5)

`ScanLotsNearingExpiryHandler` selects lots with **positive derived on-hand** whose `expiry_date` falls in `[as_of, as_of + within_days]`, inserts into `lot_expiry_alert` with unique `(tenant_id, lot_id, within_days)` and composite FKs to lot/item/bin, and records outcome rows in `scheduled_job_run`. Failures roll back alert writes then commit a `failed` job-run row with `error_message`. Worker entrypoint: `infrastructure.workers.lot_expiry_scan.run_lot_expiry_scan_for_tenant` / `run_lot_expiry_scan_all_tenants`. Alert tables remain the deduplicated operational store; durable publish goes through the transactional outbox (FR-9.2).

### Paired stock transfers (FR-5.1 / FR-5.2 / FR-5.3)

`stock_transfer` is the transfer aggregate with status machine `initiated → completed | cancelled`. Initiated and cancelled transfers have **no** ledger legs. Completing a transfer in one Unit of Work inserts exactly two append-only legs (`transfer_out` at the source bin, `transfer_in` at the destination) for the same item, lot, and quantity magnitude, then sets both leg FKs and `completed_at`. Database CHECKs reject completed+unpaired headers; a deferred trigger verifies leg types, bins, lot, and opposite signed quantities. V1 moves an **entire lot** (quantity must equal source on-hand) and relocates `inventory_lot.bin_id` to the destination so FEFO/consume keep resolving the lot. Cancel is allowed only from `initiated` (no ledger writes). Complete/cancel are **status-idempotent on `transfer_id`** (replay returns the same completed/cancelled snapshot; concurrent completes share one leg pair via `FOR UPDATE`) and HTTP state-changing routes also require `Idempotency-Key` (FR-9.1). Illegal transitions raise `TRANSFER_STATE_CONFLICT` (HTTP 409). Fault injection after the outbound leg rolls back to zero new legs and leaves status `initiated`. Completing a transfer also appends a pending `stock_transfer.completed` outbox row in the same transaction.

### Idempotency and transactional outbox (FR-9.1 / FR-9.2 / NFR-3.2)

State-changing POST/PUT endpoints (except `POST /v1/auth/token` and read-only authorization probes) require an `Idempotency-Key`. Identical retries return the stored response with no second write; the same key with a different payload returns 409 `IDEMPOTENCY_KEY_CONFLICT`. Concurrent same-key requests take a Postgres transaction advisory lock before lookup/execute so only one domain write runs; a unique-constraint collision rolls back and replays the winner. The idempotency record is committed in the same Unit of Work as the domain change. Domain mutations append pending `outbox_event` rows in that transaction (consume, receive, transfer lifecycle, counts, replenishment, stock-policy, role grants). A Postgres-polling relay (`infrastructure.workers.outbox_relay`) retries unpublished rows, records attempts, and sets `publish_status=published` only after confirmed delivery. Consumers dedupe on stable `outbox_event.id`. Kafka is not required for v1. Near-expiry / VFD / dose **alert tables** remain the operational dedupe store for scheduled scans; they are not migrated into the outbox in this release.

### Replenishment policies and approval (FR-7.1–FR-7.4)

`stock_policy` stores reorder inputs per `(tenant, item, bin)`: `average_daily_demand`, `lead_time_days`, and `safety_stock`. The reorder point is derived as `demand × lead_time_days + safety_stock` and is **never** a writable column. Hourly evaluation (`EvaluateReorderPoliciesHandler` / `reorder_policy_eval` worker) compares derived ledger on-hand to that point, inserts at most one `draft` `replenishment_request` per policy (partial unique index), and never auto-approves or dispatches. Approval and reject require `expected_version` (optimistic lock); stale concurrent decisions raise `STALE_VERSION` (HTTP 409). Dispatch requires status `approved` plus site-scoped `inventory_manager`; unapproved dispatch returns HTTP 403 `DISPATCH_NOT_APPROVED` with no purchase-order side effect. Downstream PO creation on successful dispatch is deferred.

### VFD compliance (FR-8.1–FR-8.4)

`animal_group` is a site-scoped treatment group (DEC-2: dose accumulator is the group recorded on the VFD). `vfd` stores immutable authorization **versions** under `(authorization_code, version)`; amendments create a new version row. Revocation sets `revoked_at` and never rewrites `valid_from`/`valid_to` (DEC-7). `site.timezone` (IANA) is the farm-local clock for withdrawal.

`ConsumeInventoryHandler` / `SqlAlchemyInventoryConsumer` hard-blocks `requires_vfd` products without an explicit `vfd_id` (403 `VFD_AUTHORIZATION_REQUIRED`). Applicability is evaluated at **transaction** `occurred_at` (missing/revoked/expired/wrong product → 403 `VFD_NOT_APPLICABLE`) **before** any ledger write. Overlapping VFDs are allowed only via explicit selection (DEC-1); there is no auto-pick. Dose headroom uses `SUM` of signed ledger quantities for that `vfd_id` (including offsetting corrections that copy VFD evidence), under a `FOR UPDATE` lock on the VFD row. Exact `dose_limit` is legal; overshoot returns 422 `DOSE_LIMIT_EXCEEDED` (DEC-3). Consumption `quantity_uom` must match `vfd.dose_uom` (422 `DOSE_UOM_MISMATCH`). Successful consumption requires an actor and stores `vfd_id`, `vfd_version`, and `animal_group_id` on each consumption leg (NFR-4.2). VFD rows are DB-immutable except setting `revoked_at` once (DEC-7).

Withdrawal clearance (`GET /v1/compliance/animal-groups/{id}/withdrawal-clearance`) is computed live from **consumption** ledger facts + `medical_product.withdrawal_days` in the group's site timezone — no cache and no persisted “safe to ship” flag. Evidence reconstruction (`GET /v1/compliance/vfds/{id}/evidence`) answers historical authorization from stored VFD + ledger facts alone. FR-8.4: daily `vfd_expiry_scan` emits deduplicated `VfdExpiringSoonEvent` rows (`vfd_expiry_alert`); the consume path may emit `DoseLimitApproachingEvent` (`dose_limit_alert`) when consumed/limit reaches the configured ratio (default 0.8), with correlation ids, using a savepoint so alert failure does not roll back the ledger write. Alert tables remain; durable cross-process publish uses `outbox_event`.

## Business policy rulings (DEC-1…DEC-7 / #87)

Stakeholder-approved v1 rulings for the decisions absorbed by [#87](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/87). Recording a ruling here is the gate before DEC-dependent behavior ships. Each ruling names the downstream work it unblocks.

| ID        | Source                                                                  | Ruling                                                                                                                                                                                                                                                                                                                                                                | Unblocks                               |
| --------- | ----------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| **DEC-1** | [#58](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/58) | Overlapping VFDs for the same group/product are **allowed only via explicit `vfd_id` selection** at consume time. There is no auto-pick / prohibited-overlap gate in v1; dose attribution follows the selected VFD row.                                                                                                                                               | FR-8.1, FR-8.2, evidence test ER-3     |
| **DEC-2** | [#59](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/59) | Dose limits apply to the **stable `animal_group_id` recorded on the VFD**. Animal-level attribution when membership changes mid-treatment is **out of v1**.                                                                                                                                                                                                           | FR-8.1 / FR-8.2 dose accumulator scope |
| **DEC-3** | [#60](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/60) | Reaching exactly `dose_limit` is **legal**. Reject only when `already_consumed + requested > dose_limit` (`DOSE_LIMIT_COMPARATOR = "gt"`).                                                                                                                                                                                                                            | FR-8.2                                 |
| **DEC-4** | [#61](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/61) | Over-receipt is **allowed as an explicit exception**: persist without clamp; derive line status `OVER_RECEIVED` when `qty_received > qty_ordered`; expose excess via `is_over_received` / `over_receipt_quantity`. Do **not** hard-block receive in v1.                                                                                                               | FR-3.2, FR-3.3                         |
| **DEC-5** | [#62](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/62) | **Unsolicited / off-PO receipts are disallowed** in v1. Stock-in receipts enter only through PO-line receive (lot + `purchase_order_line_receipt` + ledger in one UoW). DB CHECK requires `purchase_order_line_receipt_id` (plus lot and actual cost) on `movement_type = receipt`. No direct public receipt endpoint. Cost/provenance come from the PO receive path. | FR-3.2 / ledger receipt seam           |
| **DEC-6** | [#63](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/63) | **Mixed (multi-product) bins are allowed.** Derived bin content is multi-item (`bin_contents`); do not assume single-product-per-bin and do not redesign FR-4.4 around a single `bin_current_content` product.                                                                                                                                                        | FR-4.4                                 |
| **DEC-7** | [#64](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/64) | VFDs are **immutable version rows** under `(authorization_code, version)`. Amendments insert a new version; revocation sets `revoked_at` once and **never** rewrites `dose_limit` / `valid_from` / `valid_to`. Do not overload `valid_to` to mean revoked.                                                                                                            | VFD schema, FR-8.1 applicability       |

## Non-Negotiable Invariants

1. Stock and lot balances are derived from `input_transaction`; no writable balance column exists.
2. Ledger entries are append-only. Corrections use linked offsetting entries.
3. Every transaction follows one signed-quantity convention: positive stock-in and negative stock-out.
4. Receiving creates its lot and receipt entry atomically.
5. Multi-lot consumption is atomic and cannot create negative lot stock.
6. FEFO allocation is deterministic and protected against concurrent over-allocation.
7. A completed transfer has exactly two equal, opposite ledger legs committed atomically.
8. Count adjustments require a non-zero variance, reason, and approver; closed counts are immutable.
9. Replenishment requests are generated as drafts and cannot dispatch without human approval. Stock-policy reorder points are derived from demand, lead time, and safety stock (never manually stored). Approvals use optimistic versioning (`STALE_VERSION` on conflict).
10. VFD-controlled consumption requires an applicable VFD valid at transaction time.
11. VFD dose limits are checked before commit and protected against concurrent overshoot.
12. Withdrawal state is derived live from treatment ledger facts and product withdrawal periods.
13. Mill production and barn inventory are separate concepts linked through products and movements.
14. Every record and query is tenant-scoped; authorization is also constrained by farm/site.
15. Historical unit conversions and receipt costs retain the values used when the event occurred.
16. Domain rules remain independent of FastAPI, SQLAlchemy, and transport concerns.

## Source and Delivery Links

- Repository: https://github.com/Elmorralito/Piggies-VetPharma-Track
- Delivery board (Project 3, view 1): https://github.com/users/Elmorralito/projects/3/views/1
- Planned milestones: **M1 — Data model** and **M2 — Application / backend layer**
- Requirement-to-issue manifest: [github-backlog.md](github-backlog.md)
- Delivery approach: [strategy.md](strategy.md)
- Physical ERD (M1 in progress): [erd.md](erd.md)

The source design is the attached 139-page Monica chat export. When drafts conflict, this ontology follows its later standalone consolidated specification and implementation requirements.
