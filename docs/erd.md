# VetPharma Track — Physical ERD (M1 in progress)

Living diagram of tables delivered under **M1 — Data model**. Update this file with each schema FR. Conceptual vocabulary stays in [`context.md`](context.md).

Covered revisions: `0001`–`0011` (FR-1.1 … FR-1.4, FR-2.1 … FR-2.6, FR-3.1).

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

    app_user ||--o{ user_role : granted
    role ||--o{ user_role : assigned
    site ||--o{ user_role : scopes

    site ||--o{ barn : contains
    barn ||--o{ pen : contains
    pen ||--o{ bin : contains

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
```

## Notes

- Tenant-owned tables use composite PK `(tenant_id, id)` and composite FKs that include `tenant_id` (FR-1.1).
- Location chain is `site → barn → pen → bin` (FR-1.3). Farm/site authorization attaches at `site` via `user_role.site_id` (FR-1.4).
- Catalog: `inventory_item.item_class` is immutable; feed/medical classes require a matching 1:1 subtype row at commit (FR-2.1). `supply` has no subtype table. `medical_product` stores `requires_vfd`, `withdrawal_days`, `controlled_schedule`, and `storage_condition` with CHECKs (FR-2.2).
- Soft-deactivate (FR-2.4): hard DELETE of `inventory_item` is rejected; retire with `is_active = false`. Active-list queries default to active rows in the catalog repository; deactivated rows remain readable by id for audit.
- UoM: `uom_conversion` is directional; `item_id` null = universal factor, non-null = item override that wins for the same pair (FR-2.3). No silent inverse. Factor snapshots on ledger movements are FR-4.x.
- Feed mill (FR-2.5–2.6): `ration` versions and `ration_line` percentages are immutable; lines FK to `feed_ingredient`; deferred triggers require inclusion totals of 100 per version. `feed_batch` retains ration version, mill `lot_code`, produced quantity, and `produced_at`, and is immutable. **Mill ≠ barn:** `feed_batch` has no bin/location FK and no balance column; barn stock appears only via later ledger receipt/transfer (invariant 13).
- Procurement (FR-3.1): `supplier` + `purchase_order` + `purchase_order_line`. PO destination is `site` (auth boundary); bin receipt/lots are FR-3.2. **No writable PO `status`** — header status is derived from `confirmed_at` and receipt facts (FR-3.3). Lines carry ordered qty, UoM, unit cost, ISO currency, and optional `cancelled_at`.
