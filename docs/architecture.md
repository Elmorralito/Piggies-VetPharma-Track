# VetPharma Track — Architecture

How the running system is shaped: processes, layers, tenancy, the ledger, the workbench, and the operational paths around them.

This document is the structural map. Canonical vocabulary, functional requirements, and non-negotiable invariants live in [context.md](context.md). Physical tables live in [erd.md](erd.md). Milestone order and architecture rules live in [strategy.md](strategy.md). Requirement IDs live in [github-backlog.md](github-backlog.md). Latency and availability targets live in [slo.md](slo.md). Replica behavior lives in [horizontal-scaling.md](horizontal-scaling.md). Lab deploy lives in [multi-repo-helm-deploy.md](multi-repo-helm-deploy.md).

## 1. What the system is

VetPharma Track is a multi-tenant inventory system for pig breeding and grow-finish operations (`gilt intake → farrow → wean → grow-finish → load`). It tracks feed, medications, vaccines, and supplies across sites, barns, pens, and bins.

The system of record is an **append-only signed ledger** (`input_transaction`). Stock on hand, purchase-order receiving status, VFD dose totals, withdrawal clearance, and operational KPIs are **derived** from facts. There is no writable balance column on lots, bins, or items.

Two deployable applications share one PostgreSQL database:

| Process   | Path               | Role                                                                           |
| --------- | ------------------ | ------------------------------------------------------------------------------ |
| API       | `modules/backend`  | Hexagonal FastAPI service. Owns schema, authz, ledger writes, and workers.     |
| Workbench | `modules/frontend` | Next.js App Router UI. Browser never holds the JWT; a BFF proxies `/api/v1/*`. |

Background work (outbox relay, stock projector, expiry and reorder scans, receipt extraction) runs as separate processes against the same database. Redis and a message broker are not required. See [strategy.md](strategy.md) (v1 non-goals) and [horizontal-scaling.md](horizontal-scaling.md).

```text
Browser
  │  cookie session (httpOnly JWT)
  ▼
Next.js BFF  ──HTTP──►  FastAPI  /api/v1/*
                            │
                            │  one Unit of Work per command
                            ▼
                       PostgreSQL
                     (RLS + append-only ledger)
                            ▲
                            │
              workers: outbox · projector · scans · receipt-extract
```

Local Compose brings up Postgres, migrate, API, workers, and the frontend. Lab Helm is a push from this repo’s chart through the Papita hub; this repo does not hold kubeconfig. See the root [README](../README.md) and [multi-repo-helm-deploy.md](multi-repo-helm-deploy.md).

## 2. Bounded contexts

Contexts are **modules inside one service**, not microservices. Dependency direction is inward: presentation → application → domain. Infrastructure implements application ports and must not be imported by the domain.

| Context       | Responsibility                                                          | Primary facts                                                                                          |
| ------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Identity      | Tenant, users, owned JWT, optional external subjects, site-scoped roles | `tenant`, `app_user`, `external_identity`, `role`, `user_role`                                         |
| Location      | Site → barn → pen → bin                                                 | `site`, `barn`, `pen`, `bin`                                                                           |
| Catalog       | Items, medical/feed subtypes, UoM                                       | `inventory_item`, `medical_product`, `feed_ingredient`, `uom_conversion`                               |
| Feed mill     | Rations and mill batches (not barn stock)                               | `ration`, `ration_line`, `feed_batch`                                                                  |
| Procurement   | Suppliers, POs, partial receipts, worker purchase requests              | `supplier`, `purchase_order`, `purchase_order_line`, `purchase_order_line_receipt`, `purchase_request` |
| Lots          | Receipt batches, expiry, FEFO order                                     | `inventory_lot`                                                                                        |
| Ledger        | Signed movements; derived on-hand                                       | `input_transaction`                                                                                    |
| Transfers     | Paired legs between bins                                                | `stock_transfer`                                                                                       |
| Counts        | Physical counts and approved adjustments                                | `inventory_count`, `inventory_count_line`                                                              |
| Replenishment | Policies, draft requests, human approval                                | `stock_policy`, `replenishment_request`                                                                |
| Compliance    | VFD versions, dose limits, withdrawal                                   | `vfd`, `animal_group`                                                                                  |
| Reporting     | Non-authoritative projections                                           | `read_model_stock_on_hand`, `projector_checkpoint`                                                     |
| Platform      | Idempotency, outbox, job runs, alerts                                   | `idempotency_record`, `outbox_event`, `scheduled_job_run`                                              |
| Search        | Grant-scoped typeahead across operational kinds                         | no table of its own                                                                                    |

Vocabulary and invariants for each context: [context.md](context.md). Column-level ERD: [erd.md](erd.md).

## 3. Backend layers

Package root: `modules/backend/src/piggies_vetpharma_track`.

```text
presentation/api/     FastAPI routers, Pydantic schemas, deps, error mapping
application/          use cases (handlers) and ports (Protocols)
domain/               pure Python rules, errors, parsers — no framework imports
infrastructure/       SQLAlchemy models, repositories, auth, workers, config
reference/            static catalogs (geo, languages, currencies)
```

Rules from [strategy.md](strategy.md):

- Routers parse and serialize. One handler orchestrates one use case.
- Ports are typed `Protocol`s. Adapters are injected in `presentation/api/deps.py`.
- Each command runs in one Unit of Work (commit or full rollback).
- Domain code does not import FastAPI, Pydantic, or SQLAlchemy. Architecture tests enforce this.
- Pydantic v2 stays at the HTTP boundary. Errors use `error_code`, `message`, `details`.
- `403` is authorization or compliance. `409` is state or version conflict. `422` is validation or a domain constraint.

Public contract prefix is `/api/v1` (`API_V1_PREFIX` in `presentation/api/app.py`). Routers declare `/v1/...` and are mounted under `/api`.

### HTTP surface

| Router               | Prefix (under `/api`)             | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| -------------------- | --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| health               | `/health`                         | Liveness, readiness (Postgres only), process metrics                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| auth                 | `/v1/auth`                        | Login token, `me`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| authorization        | `/v1/authorization`               | Site-role grant probes and assignment                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| admin users / UoM    | `/v1/admin/...`                   | Tenant admin user and unit catalog                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| tenant settings      | `/v1/tenant-settings`             | Module flags, FEFO, count policy, locale                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| locations            | `/v1/locations`                   | Hierarchy CRUD and soft activate/deactivate                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| catalog              | `/v1/catalog`                     | Items, reference products, deactivate                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| procurement          | `/v1/procurement`                 | Suppliers and purchase orders                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| receipt imports      | `/v1/procurement/receipt-imports` | PDF evidence intake. Attach queues extraction. The worker stores page text and tokens and stops at `needs_review`. Thin text and a missing invoice number block later submit. `GET .../document/content` returns the PDF to an authorized user. `POST .../cancel` stops an import that is not extracting or finalized. No PO, lot, or ledger write                                                                                                                                                                                                                                                                                                                      |
| purchase requests    | `/v1/purchase-requests`           | Worker needs, approve, convert to PO                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| PO attachments       | `/v1/...`                         | Binary attachments on a PO                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| stock                | `/v1/stock`                       | On-hand, bin contents, receive, consume                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ledger               | `/v1/ledger`                      | Search and corrections                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| transfers            | `/v1/transfers`                   | Initiate, complete, cancel                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| counts               | `/v1/counts`                      | Open, lines, close                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| replenishment        | `/v1/replenishment`               | Policies, approve, dispatch                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| compliance           | `/v1/compliance`                  | VFD issue/amend/revoke, withdrawal, evidence                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| feed mill            | `/v1/feed-mill`                   | Rations and mill batches                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| consumption tracking | `/v1/consumption-tracking`        | Windowed usage charts, `?grain=site\|barn`, and `/summary` counts. Scoped to the caller's horizon (see Insights data scope)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| insights             | `/v1/insights`                    | Read-only `overview`, `purchasing` (+ `/purchasing/monthly`), `stock`, `waste`, `expiry`. Shared query dims: `site_id[]`, `barn_id[]`, `stage_id[]`, `item_class[]`, `item_id[]`, `reference_product_id[]`, `supplier_id[]`, `from`, `to`, `bucket`, `group_by`, optional `currency`. Each of those reads has `/export` (JSON `{filename, csv, rows}`, permission `insights.export`; money follows `insights.cost.view`). Saved views: `saved-views`. Reporting currency: `fx`, `fx/policy`, `fx/rates` (append-only). Overview may include `turnover` and `reported`. Admin: `settings`, `settings/overrides`, `settings/export`, `settings/import`, `scope/{user_id}` |
| search               | `/v1/search`                      | Unified operational search                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |

State-changing POST/PUT routes require `Idempotency-Key`, except `POST /v1/auth/token`, `POST /v1/auth/oauth/authorize`, `POST /v1/auth/oauth/callback`, `POST /v1/auth/oauth/select-tenant`, and read-only authorization probes. The same key with a different body returns `409 IDEMPOTENCY_KEY_CONFLICT`. The idempotency row commits in the same transaction as the domain write.

## 4. Tenancy and authorization

### Isolation

Tenant-owned tables use composite primary keys `(tenant_id, id)` and composite foreign keys that include `tenant_id`. A child cannot point at a parent in another tenant. Row-level security is `FORCE`d for the `piggies_app` role: authenticated sessions `SET LOCAL ROLE piggies_app` and set `app.tenant_id`. The root `tenant` table is excluded so login can resolve `slug` before the GUC is known. Detail: [context.md](context.md) (FR-1.1).

### Authentication

The API issues its own HS256 JWTs. Password login is email + Argon2 password, checked in every tenant before any session exists. Google and GitHub, when fully configured, prove identity for an **existing** user. Either proof returns a short-lived choice ticket and no session, even when only one tenant is eligible. The person picks a tenant or logs out. Choosing a tenant issues the owned JWT. Social login links the provider subject to the pre-created user in that tenant only. A verified email may enter every active tenant that already has that user and is not linked to a different subject. The providers do not create tenants, users, or role grants, and they are not the session token. Unverified emails and GitHub noreply addresses are rejected. The signing secret is `JWT_SECRET_KEY` (≥ 32 characters) and fails closed when missing. OAuth client secrets and redirect allowlists fail closed when only partly set. `AuthContext` carries `tenant_id`, `user_id`, email, display role codes, and the grants embedded at issue time.

Public edge (`*.agroinversionesrbsas.com`): **Cognito** owns interactive login (password + federated Google/GitHub + MFA). Piggies keeps only prove → tenant-selection ticket → owned JWT; it does not show a second portal. User creation stays admin-driven in Piggies (`app_user` + grants), with Cognito invites orchestrated from that create path. See [platform-identity-cognito.md](platform-identity-cognito.md).

**Authorization does not trust JWT role codes.** Handlers reload `user_role` rows from the database. `AuthContext.role_codes` is display-only. Architecture tests reject reading `role_codes` inside authorization helpers and inside unified search.

### Site scope

Product language says farm/site; the physical node is `site`. Grants are `(tenant, user, role, site)`.

| Role code           | Meaning                                                                          |
| ------------------- | -------------------------------------------------------------------------------- |
| `tenant_admin`      | Tenant-wide. Any grant of this role ignores site for reads the admin is allowed. |
| `inventory_manager` | Catalog, purchasing, dispatch, and ledger writes at that site.                   |
| `approver`          | Replenishment and count-adjustment approval at that site.                        |
| `veterinarian`      | VFD issue, amend, revoke, and compliance reads at that site.                     |

Barn, pen, and bin writes resolve upward to `site` before the grant check. Missing or revoked grants fail closed with HTTP 403. Detail: [context.md](context.md) (FR-1.4).

### Insights data scope

`director` is a read-only management role. Insights and consumption tracking apply a **horizon**: the live grants narrowed by the user's stored scope (`insights_user_scope.mode` of `inherit_grants`, `restricted`, or `tenant`, plus `insights_scope_rule` rows by site, barn, item, supplier, or item class). Rules OR within a dimension and AND across dimensions, a barn implies its site, and a rule set can only narrow. Only a `tenant_admin` may assign `tenant` mode. The handler reloads grants and rules on every request, requests outside the horizon return `403 INSIGHTS_SCOPE_FORBIDDEN`, and money fields are omitted (not zeroed) without `insights.cost.view` (or when `insights_cost_enabled` is off). Every Insights response carries `meta.scope` (mode, dimension counts, `empty`) and optional `notes` (for example `purchase_orders_are_site_grain` when a barn filter cannot refine site-grain PO figures). Money is always grouped by ISO currency and never summed across currencies; optional `currency=` keeps one currency. Purchase price variance is same-currency only; unit-price trend and best price group by `currency` and `quantity_uom`. Thresholds resolve through `resolve_setting`, where the narrowest level with a value wins (item, item class, site, tenant, system; a per-request scenario parameter sits above all of them), and every response reports which level supplied each value. Configuration changes append a `configuration.changed` outbox event with before and after. Stock, expiry, and money are derived from the ledger, purchase-order, lot, and policy facts at request time; `read_model_*` tables never supply a displayed number. Detail and benchmarks: [ops-dashboard-strategy.md](ops-dashboard-strategy.md). Latency: [slo.md](slo.md).

## 5. Ledger and derived state

Movement types: `receipt`, `consumption`, `waste`, `transfer_in`, `transfer_out`, `adjustment`. Positive quantity is stock-in; negative is stock-out. Database triggers reject UPDATE and DELETE on `input_transaction`. Corrections are new `adjustment` rows that fully negate the original and point at it via `corrects_transaction_id`.

```text
on_hand(tenant, item, bin, as_of?) = SUM(input_transaction.quantity)
```

Receiving a PO line is one unit of work: lot at a bin under the destination site, receipt fact with **actual** cost, and a positive ledger row linked to both. Medical lots require an expiry date. Off-PO receipts are disallowed (DEC-5). Over-receipt is an explicit `OVER_RECEIVED` status, never a silent clamp (DEC-4).

Consumption locks lots `FOR UPDATE`, derives each lot’s on-hand, and allocates by earliest expiry then oldest receipt (FEFO) when the tenant flag is on. When FEFO is off, the caller must name the lot. Insufficient stock raises before any insert. VFD-controlled medical products require an explicit `vfd_id` valid at `occurred_at`; dose headroom is checked under a lock on the VFD row before commit.

A completed transfer is exactly two legs (`transfer_out` + `transfer_in`) in one transaction, then the lot’s bin moves to the destination. Initiated and cancelled transfers have no ledger legs.

Withdrawal clearance is computed live from consumption facts plus `withdrawal_days` in the site timezone. It is not cached and returns `Cache-Control: no-store`. The stock read model is a projection for reporting; it is not the source of truth. See [horizontal-scaling.md](horizontal-scaling.md) and [slo.md](slo.md).

## 6. Request path

```text
HTTP
  → CorrelationMiddleware (correlation id)
  → router (Pydantic body, Idempotency-Key)
  → get_auth_context (JWT)
  → handler
       → reload grants
       → resolve location → site
       → assert role at that site
       → domain rules (pure)
       → repository writes
       → outbox row in the same transaction
       → commit
  → error mapper (403 / 409 / 422 / 5xx)
```

Concurrency controls:

- FEFO and VFD dose: `SELECT … FOR UPDATE` on the contended rows.
- Approvals (replenishment, some request transitions): optimistic `expected_version`; stale writers get `409 STALE_VERSION`.
- Idempotency: transaction advisory lock on the key so concurrent retries execute the write once.
- Outbox relay and projector: `FOR UPDATE SKIP LOCKED` plus a per-tenant advisory lock on the projector. See [horizontal-scaling.md](horizontal-scaling.md).

## 7. Workers

Workers are short-lived sessions, one tenant at a time. They do not hold request-scoped state.

| Worker             | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Outbox relay       | Publishes pending `outbox_event` rows; marks published only after delivery. Consumers dedupe on event id.                                                                                                                                                                                                                                                                                                                                                                                                    |
| Stock projector    | Folds outbox facts into `read_model_stock_on_hand` behind `projector_checkpoint`.                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Lot expiry scan    | Lots with positive on-hand inside the window → `lot_expiry_alert`.                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| VFD expiry scan    | Deduped `vfd_expiry_alert` rows.                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Reorder evaluation | Compares derived on-hand to `demand × lead_time + safety_stock` and inserts at most one **draft** replenishment request. Never auto-approves.                                                                                                                                                                                                                                                                                                                                                                |
| Receipt extraction | Leases one pending `receipt_extraction_run` (`FOR UPDATE SKIP LOCKED`), reads the PDF with pypdf, stores page text and tokens, and stops the import at `needs_review` or `failed`. Legacy: Compose/Helm `worker-receipt-extract` (`receipt-extract`). Offload (#171): API sets `ORCHESTRATOR_RECEIPT_EXTRACT_ENABLED` and enqueues a Hatchet `receipt-extract` task after commit; Helm `orchestrator.heavy` runs `orchestrator-heavy`. Never writes PO, lot, or ledger rows. Dual-run is safe (SKIP LOCKED). |

Alert tables are the operational dedupe store. Durable cross-process delivery is the outbox. Ledger writes succeed even if the relay is down; events stay `pending`. `/health/ready` checks Postgres only.

## 8. Search

`GET /api/v1/search` fans out across ledger rows, catalog items, purchase orders, purchase requests, and replenishment requests. Kind words in the query (`txn`, `item`, `po`, `request`, `consume`, …) narrow which sources run. Residual text is `ILIKE` against codes, names, lots, and people already joined for that kind.

Structured filters are consumed before free text and **only narrow**:

| Token                                             | Effect                                                     |
| ------------------------------------------------- | ---------------------------------------------------------- |
| `author:` / `by:` / `owner:`                      | Actor or creator. `me` is the caller’s user id.            |
| `created:>=YYYY-MM-DD` (also `<=`, `>`, `<`, `=`) | `created_at` bound. Date-only `<=` is end of that UTC day. |
| `deleted:true` / `deleted:false` / `deleted:>=…`  | Soft-delete or cancel timestamp, depending on kind.        |

Access control:

- Grants are reloaded per request. JWT `role_codes` are not consulted.
- Each kind has its own site list (`domain/search/scope.py`). A veterinarian sees items only. Ledger rows need `inventory_manager` at the site. Procurement needs `inventory_manager` or `approver`.
- `site_id` can narrow that list and cannot widen it. `bin_id` only reorders results, and only when the bin’s site is inside the caller’s horizon.
- Empty grants or an empty kind scope skip the source (fail closed).
- After each source returns, hits tagged with a `site_id` outside that kind’s scope are dropped.

Creatable masters (`inventory_item`, `supplier`, `purchase_order`, `site`, `barn`, `pen`, `bin`) store nullable `created_by_user_id`. Soft-deactivatable masters also store `deleted_at` (set on deactivate, cleared on reactivate). Purchase orders and purchase requests treat cancellation as the delete timestamp for search. Ledger rows are immutable, so a deleted filter returns no transactions.

## 9. Frontend

`modules/frontend` is a Next.js App Router workbench. The browser calls same-origin Next routes only.

```text
password login → POST /api/auth/login → API POST /api/v1/auth/token
                                       → short-lived tenant-selection ticket (no session)
                                       → select tenant → Set-Cookie httpOnly session
Google/GitHub → POST /api/auth/oauth/{provider}/start
             → API POST /api/v1/auth/oauth/authorize
             → IdP (authorization code + PKCE)
             → GET /api/auth/oauth/{provider}/callback
             → API POST /api/v1/auth/oauth/callback
             → short-lived tenant-selection ticket (no session)
             → select tenant → Set-Cookie httpOnly session
Public edge (Cognito): Envoy OIDC first; BFF exchanges Cognito identity for the
same ticket → select → session. No second password/social portal. See
platform-identity-cognito.md.
The PKCE transaction cookie is httpOnly, SameSite=Lax, and limited to `/api/auth/oauth`.
subsequent fetches → /api/v1/* rewrite/proxy → API, cookie → Authorization
mutations attach Idempotency-Key
```

Authenticated screens live under `src/app/(app)/`: home working stock (the Panel), Insights (`/insights` overview, purchasing, monthly purchases, stock, waste, expiry, and balance), catalog, locations, procurement, ledger, consume, transfers, counts, replenishment, compliance, feed mill, and admin (users, grants, UoM, tenant settings, and `/admin/insights` for defaults, overrides, scope, cards, and landing). The Panel triages today's alerts. Insights is the management read of the same ledger. Copy is in `src/i18n/messages` (`en_US`, `es_LATAM`); the tenant default locale selects the catalog. The in-app manual is `src/content/help/{en_US,es_LATAM}.ts`.

The header search box calls `GET /api/v1/search` and navigates to the screen that owns the hit (item, ledger, PO, request, replenishment).

## 10. Data ownership additions beyond the ERD snapshot

[erd.md](erd.md) tracks M1 tables through the replenishment revision and is the diagram of record for relationships. Later application revisions added, among others:

- Purchase requests and their conversion into purchase orders.
- Purchase-order attachments.
- Reference products (catalog masters that items are offers of).
- Tenant module flags, count policy, tracking windows, default locale, optional FEFO consume.
- `created_by_user_id` on creatable masters and `deleted_at` on soft-deletable masters.
- UoM type/unit catalog tables used by admin.

When the diagram and the migrations disagree, Alembic head wins; update [erd.md](erd.md) with the schema change.

## 11. Reliability properties

| Property                      | Mechanism                                                     |
| ----------------------------- | ------------------------------------------------------------- |
| No silent stock rewrite       | Append-only ledger + DB triggers                              |
| No partial receive            | Lot + receipt + ledger in one UoW; fault injection tests      |
| No partial transfer           | Two legs or rollback; deferred pairing trigger                |
| No negative lot from consume  | Lock, derive, allocate, or abort                              |
| No VFD overshoot              | Lock VFD, sum consumption, reject before insert               |
| No cross-tenant read          | Composite FKs + RLS                                           |
| No stale authz                | Grants reloaded per command and per search                    |
| No double submit              | Idempotency key + advisory lock                               |
| No auto-dispatch              | Replenishment stays draft until a human approves              |
| Derived, not stored, balances | SUM of ledger; PO status from receipts; withdrawal from facts |

Business rulings DEC-1 through DEC-7 are in [context.md](context.md). Invariant list is in the same file. Performance numbers (10k-row stock p95, 500-lot FEFO p95, 99.9% ledger-write availability) are in [slo.md](slo.md).

## 12. Repository map

```text
modules/backend/          API, domain, Alembic, workers, pytest
modules/frontend/         Next.js workbench
deploy/helm/              Umbrella chart (lab)
deploy/scripts/           Compose up; Helm dispatch to the hub
docs/                     This file and the companions listed at the top
.github/                  CI, image release, papita-helm dispatch
```

Schema changes are reversible Alembic revisions under `modules/backend/alembic/versions`. Do not mix schema and data migrations in one revision ([strategy.md](strategy.md)).
