# Ops and Management Dashboard — Strategy, Design, and Implementation Plan

Deep dive for [#144 — feat: [operate] Dedicated ops dashboard for balance alerts, location situation, and KPI guidance](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/144). Milestone M2. Backlog ID is TBD on the issue and is not invented here.

Companion documents: [ops-dashboard-user-manual-draft.md](ops-dashboard-user-manual-draft.md) (full EN + `es_LATAM` user-manual drafts for every affected module), [context.md](context.md) (vocabulary, invariants, DEC rulings), [architecture.md](architecture.md) (layers, derived state, HTTP surface), [slo.md](slo.md) (latency targets), [strategy.md](strategy.md) (architecture rules, verification gates).

## 0. Product decisions (owner answers, 2026-11-05)

These override the issue body where they conflict. The issue's **Out of scope** list must be updated before implementation starts (see §0.1).

| #   | Question                   | Decision                                                                                                                                                                                                                              | Consequence in this plan                                                                                                                                                                  |
| --- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | Audience                   | Directors and management. Purpose: find better ways to buy supplies and drugs, locate pain points and overbought scenarios, and make cost management of the operation more efficient. Segmentable by tenant, site, barn, and further. | New **Insights** area for management (§7) built on cost-aware KPIs (§4). The operational Panel `/` stays for barn staff and managers.                                                     |
| D2  | Redirect                   | "Best and most efficient route."                                                                                                                                                                                                      | `/counts` becomes a `next.config` `redirects()` entry to `/insights/balance` (§7.3). One hop, resolved before Proxy and rendering, query string passed through.                           |
| D3  | Scoping                    | Isolated by tenant first; fine-grained by user, product, site, and barn as the tenant owner decides.                                                                                                                                  | Three-layer access model: tenant RLS → `insights.*` permissions → per-user data-scope rules across dimensions (§6). Tracking reads get a server-side horizon.                             |
| D4  | Expiry                     | Behind the compliance flag, configurable in the admin console.                                                                                                                                                                        | Expiry views require `compliance_module_enabled`; windows, buckets, and scan horizon become tenant settings (§5.4); the worker reads them instead of the hard-coded 30 days.              |
| D5  | Days of cover              | Default is our call; make it as configurable and flexible as possible.                                                                                                                                                                | Default: trailing 30 days, at-risk below 14 days, excess above 90 days. Demand basis, thresholds, and overrides per site / item class / item are all configurable (§5.3).                 |
| D6  | Copy review                | Review as many times as needed.                                                                                                                                                                                                       | Five documented review passes (§9.3). Correction found: the product uses informal `tú` in `es_LATAM`, not `usted`.                                                                        |
| D7  | Configurability and manual | Make the feature and platform as configurable as possible; detail everything in the user manual modules.                                                                                                                              | Configuration model with precedence and audit (§5); complete manual drafts for `insights` (new), `dashboard`, `admin`, `getting-started`, `compliance`, and the glossary (companion doc). |

### 0.1 Issue changes required

- Remove "Cost/currency KPI dashboards" from Out of scope (D1).
- Remove "Per-item or per-metric band overrides" from Out of scope (D7). The tenant window stays the default; overrides are explicit, audited, and narrower-scope-wins.
- Change the audience in the Summary from "operators" to "operators (Panel) and directors/management (Insights)".
- Keep out of scope: writable or cached balance tables, VFD/dose command center with acknowledge/snooze/assign, replacing other modules, mobile-native app, ML forecasting (`AGENTS.md`).

## 1. Executive summary

- Two surfaces, one data foundation. The **Panel** (`/`) stays an operational triage screen. The new **Insights** area (`/insights/*`) serves management with spend, waste, excess, expiry exposure, supplier price and lead-time performance, and the existing ordered/received/consumed band. All of it can be segmented by tenant, site, barn, production stage, item class, product, and supplier.
- Every number is derived at request time from facts that already exist. Receipt legs carry actual `unit_cost` and `currency`. Consumption, waste, and adjustment legs are costed through their lot's receipt leg, which gives actual lot cost (FEFO-consistent). PO lines carry agreed `unit_cost`. No KPI or balance tables are added. The only new tables hold configuration (scope rules, overrides, saved views).
- Access is tenant-isolated (existing RLS). On top of that, a tenant admin decides who sees Insights (`insights.view`), who sees money (`insights.cost.view`), who configures (`insights.configure`), and which slice each user sees (scope rules by site, barn, product, item class, supplier, stage). The same horizon closes a real gap: `GET /v1/consumption-tracking` currently has no server-side site filter.
- Configuration follows one pattern across the platform: a tenant default, optional overrides by site, item class, or item (narrowest wins), and a per-view override in the URL that is never stored. Every change is validated in the domain, version-checked, and audited through the outbox.
- The work is phased so that security and scope ship first (Phase 1). The Insights read API and UI follow (Phases 2–3), then admin configuration (Phase 4), expiry (Phase 5), and seeds, manual, and benchmarks (Phase 6). Reporting currency with FX rates is optional (Phase 7).

## 2. Current state

### 2.1 What exists

| Surface               | Location                                                                                                                                                                                                                                                        | Behavior today                                                                                                                                                                                                                        |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Panel `/`             | `modules/frontend/src/app/(app)/HomeClient.tsx`                                                                                                                                                                                                                 | Renders `TrackingClient embedded` for `inventory_manager` / `approver` / `tenant_admin` (display-only check via `grantRoleCodes`), plus `WorkingStockPanel` when a working bin is selected.                                           |
| Balance report        | `modules/frontend/src/app/(app)/counts/TrackingClient.tsx`, `BalanceChart.tsx`, `ChartWindow.tsx`                                                                                                                                                               | Filters (period, site, item, metric, alerts-only), chart window, paged table, status badges, admin-only `Configurar ventana` / `Configure` link to `/admin`.                                                                          |
| `/counts`             | `modules/frontend/src/app/(app)/counts/page.tsx`                                                                                                                                                                                                                | Server component that calls `redirect()` to `/` with the query rebuilt by hand.                                                                                                                                                       |
| Balance window config | `modules/frontend/src/app/(app)/admin/page.tsx` (`BALANCE_ENTRY`, `kind: "balance"`)                                                                                                                                                                            | Edits the four `tracking_*` tenant settings.                                                                                                                                                                                          |
| Help                  | `modules/frontend/src/content/help/{en_US,es_LATAM}.ts`; anchors in `src/lib/modules.ts` `HELP_ANCHORS`; block kinds in `src/content/help/types.ts` (`p`, `steps`, `list`, `fields`, `statuses`, `errors`, `note`, `subheading`; optional per-section `access`) | Pages: `getting-started`, `dashboard`, `locations`, `suppliers`, `catalog`, `consume`, `procurement`, `transfers`, `ledger`, `replenishment`, `compliance`, `admin`. Every locale must define every page, section, and glossary term. |

### 2.2 Data contract of `GET /v1/consumption-tracking`

- Query: `period` (`current` | `previous`), `site_id`, `item_id`, `alerts_only`, `limit` ≤ 1000, chart preset or range, optional `chart_bucket`.
- Grain: item × site; periods bucketed in site-local time.
- `ordered` = non-cancelled lines on confirmed, non-cancelled POs by `confirmed_at` at the destination site. `received` = supplier receipts + `transfer_in` from a different site. `consumed` = `consumption` legs.
- Band (`domain/consumption_tracking/band.py`): mean of the last `lookback_periods` periods ± percent or σ; lower clamped at 0. `above` is conclusive mid-period; `below` only when the period is complete; `insufficient_history` when history is shorter than the lookback.
- **Authorization gap:** only `get_auth_context`; no grant reload, no site filter. A single-site approver receives every site.

### 2.3 Facts available for cost and segmentation

| Fact                                         | Columns                                                                                                                                                                                             | Notes                                                                                                                                               |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| `input_transaction`                          | `item_id`, `bin_id`, `lot_id`, `movement_type`, `quantity`, `quantity_uom`, `unit_cost?`, `currency?`, `occurred_at`, `purchase_order_line_receipt_id?`, `reason_code?`, `corrects_transaction_id?` | `unit_cost`/`currency` are set on `receipt` legs (DB CHECK) and copied onto corrections. Other legs carry `lot_id`, which leads to the receipt leg. |
| `inventory_lot`                              | `item_id`, `bin_id` (current), `purchase_order_line_id`, `lot_code`, `expiry_date?`, `received_at`                                                                                                  | Created atomically with exactly one receipt (FR-3.2). Transfers move `bin_id`.                                                                      |
| `purchase_order` / `_line` / `_line_receipt` | destination `site`, `supplier`, `confirmed_at`, `cancelled_at`; line `qty_ordered`, `unit_cost`, `currency`; receipt `quantity`, actual `unit_cost`, `currency`, `received_at`                      | Agreed vs actual price; lead time `confirmed_at → received_at`. POs are **site**-grain; there is no barn on a PO.                                   |
| Location tree                                | `site → barn → pen → bin`, `site.timezone`, production stage fields on nodes                                                                                                                        | Stage enables segmentation along `gilt intake → farrow → wean → grow-finish → load`.                                                                |
| Catalog                                      | `inventory_item.item_class`, `reference_product`, `supplier_id`                                                                                                                                     | Product and category dimensions.                                                                                                                    |
| `stock_policy`                               | per item × bin: `average_daily_demand`, `lead_time_days`, `safety_stock`                                                                                                                            | Optional input to cover thresholds.                                                                                                                 |
| `lot_expiry_alert`                           | lot, item, bin, `within_days`                                                                                                                                                                       | Written by `lot_expiry_scan` with `within_days=30` hard-coded in `infrastructure/workers/lot_expiry_scan.py`. No read API.                          |

### 2.4 Gaps relative to the decisions

1. No management view, no cost KPIs, no segmentation beyond site.
2. No triage workflow, guidance, or next actions on alerts.
3. No server-side data scope on tracking reads.
4. Configuration is limited to four tenant-wide tracking settings plus module flags; nothing is overridable by site, category, or product.
5. Expiry horizon is a worker constant.
6. The manual describes only the current Panel.

## 3. External research and benchmarks

Used to validate KPI definitions, default thresholds, compliance expectations, and triage UX.

| Topic                    | Finding used                                                                                                                                                                                     | Source                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Days of supply           | On-hand ÷ average daily demand over a declared window; report the zero-demand case explicitly.                                                                                                   | [Summit Analytics KPI dictionary](https://summit-bi.com/resources/kpi)                                                                                                                                                                                                                                                                                                                                                                                              |
| Excess and obsolete      | Excess = Σ max(on-hand − target, 0) × unit cost, with the target set by a declared coverage horizon.                                                                                             | [Summit Analytics](https://summit-bi.com/resources/kpi)                                                                                                                                                                                                                                                                                                                                                                                                             |
| Stockout rate, fill rate | Consistent denominators (item-location-day; ordered units).                                                                                                                                      | [Xorosoft inventory KPIs](https://xorosoft.com/inventory-control-kpis/), [APQC](https://www.apqc.org/How-Can-Inventory-and-Demand-Planning-Be-Measured-and-Improved)                                                                                                                                                                                                                                                                                                |
| Expiry buckets           | Expired / ≤30 / 31–60 / 61–90 days, adapted to policy.                                                                                                                                           | [DataFlip pharmacy dashboard guide](https://dataflip.co/blogs/bi/power-bi-pharmacy-inventory-dashboard-kpis-examples-and-design-guide)                                                                                                                                                                                                                                                                                                                              |
| Veterinary norms         | Days on hand 30–60; waste < 3% of inventory value; turnover 6–12×/yr; overbuying on bulk discounts is a top driver of expired-drug waste; track waste reasons.                                   | [PetChart](https://www.pet-chart.com/resources/blog/vet-clinic-inventory-management), [Veterinary Business Guide](https://veterinarybusinessguide.com/reducing-inventory-waste-in-veterinary-clinics/), [Simmons](https://simmonsinc.com/transforming-your-veterinary-pharmacy/), [IDEXX Cornerstone workbook](https://software.idexx.com/sites/default/files/software-downloads/cornerstone-coach-improving-inventory-management-performance-83_0.pdf)             |
| Holding cost             | Holding costs 8–20% of unit cost; ordering/labor 15–20%. Supports a "too many small orders" KPI alongside excess.                                                                                | [Simmons](https://simmonsinc.com/transforming-your-veterinary-pharmacy/)                                                                                                                                                                                                                                                                                                                                                                                            |
| Swine compliance         | Inventory and treatment records should reconcile; "if purchases far exceed treatments, determine whether treatments are recorded" (PQA Plus). VFD records kept 2 years; VFD validity ≤ 6 months. | [FDA records guidance](https://www.fda.gov/animal-veterinary/animal-health-literacy/adequate-records-help-prevent-illegal-drug-residues-and-ensure-food-safety), [UMN Extension](https://extension.umn.edu/agriculture/animals-and-livestock/swine/fda-antibiotic-regulations-for-pork-producers), [PQA Plus](https://www.yumpu.com/en/document/view/25434652/pqa-plus-manual-national-pork-board), [AASV](https://www.aasv.org/wp-content/uploads/2024/05/VFD.pdf) |
| Triage UX                | 3–5 decision KPIs in the first row, each with unit, period, baseline, threshold provenance, and freshness; every alert has a next action; status never relies on color alone.                    | [Interface Lab](https://www.interfacelab.design/en/knowledge/dashboard-kpi-alert-triage), [NN/g](https://www.nngroup.com/articles/dashboards-preattentive/), [Juice Analytics](https://www.juiceanalytics.com/writing/dashboard-alerts-checklist)                                                                                                                                                                                                                   |
| Next.js 16.4 redirects   | `next.config` `redirects()` runs before Proxy; request query values pass through to the destination; `permanent` selects 307 or 308.                                                             | `modules/frontend/node_modules/next/dist/docs/01-app/02-guides/redirecting.md`, `.../next-config-js/redirects.md`                                                                                                                                                                                                                                                                                                                                                   |

## 4. KPI and metric assessment

### 4.1 Dimensions and grains

Every Insights read accepts the same dimension filters and one `group_by`.

| Dimension        | Param                                                | Source                                              | Available for                                                                                                                         |
| ---------------- | ---------------------------------------------------- | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Tenant           | implicit                                             | RLS                                                 | all                                                                                                                                   |
| Site             | `site_id[]`                                          | bin → pen → barn → site; PO destination             | all                                                                                                                                   |
| Barn             | `barn_id[]`                                          | bin → pen → barn                                    | ledger-based KPIs only. PO-based KPIs (committed spend, price variance, lead time) are site-grain and show "site only" at barn grain. |
| Production stage | `stage_id[]`                                         | effective stage on the location node                | ledger-based KPIs                                                                                                                     |
| Item class       | `item_class[]`                                       | `inventory_item.item_class`                         | all                                                                                                                                   |
| Product          | `item_id[]`, `reference_product_id[]`                | catalog                                             | all                                                                                                                                   |
| Supplier         | `supplier_id[]`                                      | PO supplier, via lot → PO line → PO for ledger legs | all                                                                                                                                   |
| Time             | `from`, `to`, `bucket` ∈ day/week/month/quarter/year | site-local dates                                    | all                                                                                                                                   |
| Currency         | `currency`                                           | receipt / PO line                                   | money KPIs; see §4.4                                                                                                                  |

### 4.2 Assessment

Roles: DIR = directors/management with `insights.view` (+ `insights.cost.view` for money). IM = `inventory_manager`. AP = `approver`. TA = `tenant_admin`. VET = `veterinarian`.

| #   | KPI                                   | Definition and derivation                                                                                                                    | Decision enabled                                                           | Business value                                                | Limitations                                                                                      | Verdict                                       |
| --- | ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ | --------------------------------------------- |
| 1   | Committed spend                       | Σ `qty_ordered × unit_cost` on confirmed, non-cancelled PO lines, bucketed by `confirmed_at`                                                 | Where is money being committed, by site, supplier, and category?           | Primary budget control lever                                  | Site grain; PO currency                                                                          | **Keep — MVP**                                |
| 2   | Received spend (actual)               | Σ receipt `quantity × unit_cost` from receipt legs                                                                                           | What did we actually pay?                                                  | Truth for cost accounting                                     | —                                                                                                | **Keep — MVP**                                |
| 3   | Consumed cost                         | Σ \|consumption qty\| × lot receipt `unit_cost`                                                                                              | What does each stage, barn, or product actually cost to run?               | Cost-to-operate per stage or barn; the core management number | Lots without a receipt leg are impossible by DEC-5; counted as "uncosted" if found               | **Keep — MVP**                                |
| 4   | Waste cost                            | Σ \|waste qty\| × lot cost, split by `reason_code`                                                                                           | What are we throwing away, and why?                                        | Literature's top vet-pharma loss; < 3% target                 | Depends on staff recording waste                                                                 | **Keep — MVP**                                |
| 5   | Waste rate                            | Waste cost ÷ (consumed cost + waste cost) over the range                                                                                     | Is waste under control?                                                    | Benchmarkable (< 3%)                                          | Small denominators are noisy, so it is hidden when consumed cost is below a configurable minimum | **Keep — MVP**                                |
| 6   | Inventory value on hand               | Σ per-lot on-hand × lot cost, as of a date                                                                                                   | How much capital is on the shelf, and where?                               | Holding cost visibility                                       | As-of queries cost more; capped range                                                            | **Keep — MVP**                                |
| 7   | Excess (overbought) value             | Σ max(on-hand − `cover_max_days` × ADD, 0) × avg lot cost per item × scope                                                                   | Which products and sites are overbought?                                   | Directly answers D1                                           | ADD is a trailing average, not a forecast                                                        | **Keep — MVP strip**                          |
| 8   | Purchased vs consumed ratio           | Received qty ÷ consumed qty over the range                                                                                                   | Are we buying faster than we use?                                          | PQA reconciliation and an overbuy signal                      | Seasonal herd changes; read with the band                                                        | **Keep — MVP**                                |
| 9   | Ordered / received / consumed vs band | Existing tracking report, now also at barn grain for received and consumed                                                                   | Abnormal periods per product and site                                      | Existing value; now scoped and configurable                   | `below` only on closed periods                                                                   | **Keep — MVP (moved to `/insights/balance`)** |
| 10  | Days of cover                         | On-hand ÷ ADD (basis configurable, §5.3)                                                                                                     | Will we run out, or are we sitting on too much?                            | Stockout prevention and excess detection from one number      | Zero ADD shows "no recent use"                                                                   | **Keep — MVP**                                |
| 11  | Stock-out now                         | Items with on-hand ≤ 0 and ADD > 0                                                                                                           | Immediate operational risk                                                 | Avoids emergency purchases, which cost more                   | Point in time                                                                                    | **Keep — Panel and Insights**                 |
| 12  | Purchase price variance (PPV)         | Σ (receipt `unit_cost` − PO line `unit_cost`) × receipt qty, same currency                                                                   | Are suppliers invoicing above the agreed price?                            | Direct savings recovery                                       | Same-currency lines only                                                                         | **Keep — MVP**                                |
| 13  | Unit price trend and best price       | Weighted average receipt `unit_cost` per item per bucket, per supplier; lowest supplier price in range                                       | Are we paying more over time? Which supplier is cheapest for this product? | "Better ways to buy" (D1)                                     | Pack-size/UoM differences require the same `quantity_uom`                                        | **Keep — MVP**                                |
| 14  | Supplier lead time                    | Median and p90 days from `confirmed_at` to first receipt per line; vs policy `lead_time_days`                                                | Which suppliers are reliable, and are policies realistic?                  | Right-sizes safety stock (less excess)                        | Open lines are excluded until received                                                           | **Keep — Phase 3**                            |
| 15  | Supplier fill rate                    | Received ÷ ordered on lines whose PO was confirmed more than `fill_rate_grace_days` ago; `OVER_RECEIVED` capped at 100% and shown separately | Supplier performance                                                       | Fill-rate analog                                              | Grace period is configurable                                                                     | **Keep — Phase 3**                            |
| 16  | Order fragmentation                   | POs per item per month and average line value                                                                                                | Can orders be consolidated?                                                | Ordering cost is 15–20% of unit cost                          | Heuristic                                                                                        | **Keep — Phase 3**                            |
| 17  | Expiring value by bucket              | Σ lot on-hand × lot cost for lots expiring within each configured bucket; expired-on-hand separately                                         | Rotate, transfer, return, or stop buying                                   | Prevents the largest avoidable waste                          | Compliance flag (D4); feed lots need an expiry recorded                                          | **Keep — Phase 5**                            |
| 18  | Adjustment value                      | Σ adjustment legs (non-correction, count-driven) × lot cost                                                                                  | Shrinkage and count accuracy cost                                          | Loss visibility                                               | Corrections excluded via `corrects_transaction_id`                                               | **Keep — Phase 3**                            |
| 19  | Turnover                              | Consumed cost ÷ average inventory value (period-end as-of samples)                                                                           | Is capital moving?                                                         | 6–12×/yr benchmark                                            | Expensive: N as-of samples; range cap                                                            | **Defer — Phase 7**                           |
| 20  | Replenishment drafts pending          | Count of draft requests in scope                                                                                                             | Is approval work piling up?                                                | Closes the loop with replenishment                            | Flag-gated                                                                                       | **Keep — Panel**                              |
| 21  | Insufficient-history share            | Share of rows without a band                                                                                                                 | Is the lookback too long?                                                  | Admin guidance                                                | Diagnostic                                                                                       | **Keep — admin hint**                         |
| 22  | Data freshness                        | `as_of`, latest `occurred_at` in scope                                                                                                       | Trust                                                                      | UX norm                                                       | —                                                                                                | **Keep — all views**                          |
| 23  | VFD expiring / dose headroom          | Compliance alert tables                                                                                                                      | Compliance exposure                                                        | High                                                          | Command center out of scope                                                                      | **Defer**                                     |

### 4.3 Default KPI strips (configurable, §5.5)

Insights overview, for DIR with cost permission:

1. Received spend (range) with change vs the previous equal range.
2. Consumed cost (range) with the breakdown by stage or barn as a sparkline.
3. Excess value, linking to the overbought list.
4. Waste cost and waste rate, with threshold provenance ("tenant target 3%").
5. Expiring value ≤ first bucket (only with the compliance flag).

Without `insights.cost.view` the same strip shows quantities: received qty, consumed qty, excess days of cover, waste qty, expiring lots.

Panel `/` (operational) keeps four cards: alerts above band (current), alerts below band (last complete), stock-outs now, and replenishment drafts pending (flag) or rows without a baseline.

### 4.4 Currency

There is no tenant reporting currency and no FX data today. MVP rule: money KPIs are always grouped by `currency`. A mixed-currency scope shows one subtotal per currency and a note, and never adds across currencies. Shared Insights reads accept an optional singular `currency` query parameter (case-insensitive; normalised to uppercase) that keeps only that currency on money and valued-stock paths; an unknown code returns empty money, not an error. Phase 7 (optional) adds `reporting_currency` plus an admin-maintained, dated `fx_rate` reference table. Conversion then happens at read time using the rate effective on the receipt date, which respects invariant 15.

## 5. Configuration model

### 5.1 Principles

- **One resolution rule everywhere:** per-view URL override (never stored) → item → item class → site → tenant default → system default. The narrowest scope wins.
- **Pure resolution:** `domain/configuration/resolve.py` takes the setting key, the candidate overrides, and the fact's scope, and returns the effective value plus its **provenance** (which level supplied it). The UI shows provenance next to every threshold ("band ±25% · set for Medical products").
- **Validated in the domain** (ranges, enums), version-checked for overrides, scope and saved views (`expected_version`, `409 STALE_VERSION`; tenant-level settings follow the existing `PATCH /v1/tenant/settings`, which has no version), idempotent (`Idempotency-Key`), and audited (`outbox_event` `configuration.changed` with before/after values and actor).
- **No KPI values stored.** Configuration tables hold inputs only.

### 5.2 Settings catalog

System defaults are shown in parentheses. "Overridable" means the setting can also be set by site, item class, or item.

| Group       | Key                                                                                                                                   | Type and range                                         | Overridable            | Notes                                                                                                                                   |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ | ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Modules     | `insights_module_enabled` (true)                                                                                                      | bool                                                   | no                     | Hides `/insights` when off                                                                                                              |
| Modules     | `insights_cost_enabled` (true)                                                                                                        | bool                                                   | no                     | Tenant-wide kill switch for money columns                                                                                               |
| Balance     | `tracking_granularity` (month), `tracking_lookback_periods` (3), `tracking_tolerance_mode` (percent), `tracking_tolerance_value` (25) | existing                                               | **yes**                | Overrides reverse the issue's out-of-scope bullet (D7)                                                                                  |
| Balance     | `tracking_metrics_alerting` (ordered, received, consumed)                                                                             | set                                                    | yes                    | Silence a metric for a scope without hiding it                                                                                          |
| Cover       | `cover_demand_basis` (`trailing_days`)                                                                                                | `trailing_days` \| `tracking_window` \| `stock_policy` | yes                    | `stock_policy` falls back to trailing when no policy exists                                                                             |
| Cover       | `cover_trailing_days` (30)                                                                                                            | 7–365                                                  | yes                    |                                                                                                                                         |
| Cover       | `cover_min_days` (14)                                                                                                                 | 0–365                                                  | yes                    | "At risk" below this. If `cover_use_policy_lead_time` is set and a policy exists, the minimum is `lead_time_days` + safety stock ÷ ADD. |
| Cover       | `cover_use_policy_lead_time` (true)                                                                                                   | bool                                                   | yes                    |                                                                                                                                         |
| Cover       | `cover_max_days` (90)                                                                                                                 | 1–730, > min                                           | yes                    | "Excess" above this; drives KPI 7                                                                                                       |
| Waste       | `waste_rate_target_pct` (3)                                                                                                           | 0–100                                                  | yes                    |                                                                                                                                         |
| Waste       | `waste_rate_min_cost` (0)                                                                                                             | ≥ 0 per currency                                       | no                     | Hides the rate on tiny denominators                                                                                                     |
| Price       | `ppv_tolerance_pct` (2)                                                                                                               | 0–100                                                  | yes                    | PPV rows inside tolerance are not flagged                                                                                               |
| Supplier    | `fill_rate_grace_days` (14)                                                                                                           | 0–180                                                  | no                     |                                                                                                                                         |
| Supplier    | `lead_time_tolerance_pct` (25)                                                                                                        | 0–500                                                  | yes                    | Flags actual lead time above policy × (1 + tol)                                                                                         |
| Expiry (D4) | `expiry_buckets_days` ([30, 60, 90])                                                                                                  | 1–5 ascending values in 1–730                          | yes (item class, item) | Requires `compliance_module_enabled`                                                                                                    |
| Expiry      | `expiry_scan_within_days` (max bucket)                                                                                                | 1–730                                                  | no                     | Read by `lot_expiry_scan`, replacing the hard-coded 30                                                                                  |
| Expiry      | `expiry_include_feed` (false)                                                                                                         | bool                                                   | no                     | Feed lots often lack expiry dates                                                                                                       |
| Ranges      | `insights_default_range` (last 3 months), `insights_default_bucket` (month), `insights_max_range_days` (731)                          | enum / int                                             | no                     | Caps query cost                                                                                                                         |
| Landing     | `landing_route_by_role` ({ director: `/insights`, others: `/` })                                                                      | map role → allowed route                               | no                     | Applied after sign-in                                                                                                                   |
| KPI catalog | `insights_kpi_cards` (§4.3 order), `panel_kpi_cards`                                                                                  | ordered list of KPI codes, 3–6                         | no                     | Disabled KPIs are hidden, not deleted                                                                                                   |

### 5.3 Days of cover in detail (D5)

```text
ADD(scope)        = consumption over basis ÷ days in basis       (basis per cover_demand_basis)
cover_days        = on_hand ÷ ADD                                 (ADD = 0 → "no recent use")
at_risk           = cover_days < effective cover_min_days
excess            = cover_days > effective cover_max_days
excess_qty        = max(on_hand − cover_max_days × ADD, 0)
excess_value      = excess_qty × weighted avg lot cost of on-hand lots
```

The per-view override `?cover_days=60&cover_basis=tracking_window` lets a director try a scenario without changing tenant settings. The UI labels the result "scenario" and offers "Save as default" only to holders of `insights.configure`.

### 5.4 Expiry configuration (D4)

The admin console gets an **Expiry exposure** tile under Compliance, visible only when `compliance_module_enabled`. It edits the buckets, scan horizon, feed inclusion, and per item class or item overrides (for example vaccines with [15, 30, 60]). `infrastructure/workers/lot_expiry_scan.py` reads `expiry_scan_within_days` per tenant. Existing `lot_expiry_alert` rows with `within_days=30` stay valid because the unique key includes `within_days`.

### 5.5 Configuration tables (inputs only)

```text
configuration_override (tenant_id, id, setting_key, scope_kind {site,item_class,item},
                        scope_value, value jsonb, version, created_by_user_id, created_at,
                        revoked_at, revoked_by_user_id)
  unique active (tenant_id, setting_key, scope_kind, scope_value) WHERE revoked_at IS NULL
insights_scope_rule    (§6.3)
insights_user_scope    (tenant_id, user_id, mode {inherit_grants,tenant,restricted}, version,
                        updated_by_user_id, updated_at)       -- one row per user, absent = inherit_grants
insights_saved_view    (tenant_id, id, owner_user_id, name, route, params jsonb,
                        is_default, shared_with_tenant, version, created_at, updated_at)
```

Tenant-level keys extend the existing tenant settings row and `PATCH /v1/tenant/settings`. Each new tenant column lands with the phase that first reads it, so no schema ships unused. Overrides are revoked, never updated in place, so history survives for audit.

## 6. Access and data scope (D3)

### 6.1 Layers

1. **Tenant isolation:** unchanged (composite FKs + `FORCE` RLS). Nothing in Insights crosses tenants.
2. **Capability:** new permissions in `domain/identity/permissions.py`: `insights.view`, `insights.cost.view`, `insights.configure`, `insights.scope.assign`. A new built-in role `director` bundles view and cost view. `tenant_admin` holds all four. Custom roles can bundle any subset (existing `role_permission`).
3. **Data scope:** which slice of tenant facts a user sees, resolved server-side for every Insights and tracking read.

### 6.2 Scope modes per user

| Mode                       | Who can set it                     | Horizon                                                                                                                  |
| -------------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `inherit_grants` (default) | automatic                          | Sites where the user holds a role bundling `insights.view` (or the Balance roles for tracking reads)                     |
| `tenant`                   | `tenant_admin` only                | All sites in the tenant, including future sites. This is how directors without site grants get tenant-wide views.        |
| `restricted`               | holders of `insights.scope.assign` | Only what the user's rules allow, and never wider than `inherit_grants` unless a `tenant_admin` set the base to `tenant` |

### 6.3 Scope rules

```text
insights_scope_rule (tenant_id, id, user_id, dimension
                     {site, barn, item, item_class, reference_product, supplier, production_stage},
                     value, created_by_user_id, created_at, revoked_at, revoked_by_user_id)
```

Semantics, implemented as a pure function `domain/insights/scope.py::resolve_scope(mode, grant_scope, rules, barn_sites, requested_site_id) → ResolvedScope`. It reuses the `SiteScope` idiom of unified search (`None` = whole tenant, a tuple = explicit sites). Rules apply only in `restricted` mode:

- Within a dimension, rules are OR-ed: site A **or** site B.
- Across dimensions, rules are AND-ed: (site A or B) **and** (item class = medical).
- A barn rule implies its site. A stage rule matches facts whose bin resolves to a node with that effective stage.
- Rules only narrow the base horizon. An empty result fails closed (empty data with `scope_empty: true`, not an error). An explicit out-of-scope filter (`site_id` outside the horizon) returns `403 INSIGHTS_SCOPE_FORBIDDEN`.
- Money columns require `insights.cost.view` **and** `insights_cost_enabled`. Without them, money fields are omitted from the response (not zeroed), and cost-only endpoints return `403 INSIGHTS_COST_FORBIDDEN`.
- Every response includes `meta.scope` (mode, dimension counts, `empty`) so the UI can show "Viewing: Site North · Barns 1–2 · Medical products" (issue wording: `scope_summary` / `scope_empty`).
- Grants and rules are reloaded per request (architecture rule: never trust JWT `role_codes`).

### 6.4 Applying the horizon to existing reads

`GET /v1/consumption-tracking` and the new `/summary` resolve the same horizon (Balance roles → sites). `ListConsumptionTrackingHandler` receives `site_ids` and a product predicate and passes them to both `period_totals` and `first_activity_dates`. This is a security correction and ships in Phase 1 with a release note (the owner chose fine-grained isolation over silent widening).

## 7. Information architecture and routes

### 7.1 Surfaces

```text
/                         Panel (operational): KPI strip, alert triage, situation by site/barn, working stock rail
/insights                 Overview: strip (§4.3), spend by dimension, top overbought, top waste, expiring
/insights/purchasing      Spend (committed vs received), PPV, price trend and best price (API). Supplier lead time, fill rate, and fragmentation remain Phase 3 API work (KPI table §4.2)
/insights/stock           Inventory value, days of cover (at-risk / excess lists), purchased-vs-consumed, stock-out now, by site/barn/stage
/insights/waste           Waste cost and rate by reason, product, barn, stage; adjustment value
/insights/expiry          Expiring value by bucket, expired-on-hand (compliance flag)
/insights/balance         Full ordered/received/consumed vs band report (moved TrackingClient), site or barn grain
/admin#insights           Insights settings, KPI catalog, landing pages
/admin#insights-scope     Per-user scope mode and rules
/admin#balance_window     Tenant window + overrides (existing tile, extended)
/admin#expiry             Expiry exposure tile (compliance flag)
```

Shared controls on every Insights page: a dimension filter bar (site, barn, stage, item class, product, supplier), group-by, range and bucket, currency, saved views, and a freshness and scope line. All filter state lives in the URL, so views can be bookmarked, shared, and restored with Back.

### 7.2 Panel triage (unchanged intent, smaller payload)

The Panel calls `/v1/consumption-tracking/summary` and `alerts_only=1` without chart params. Alert rows, ordering, guidance keys, and deep links follow §8.

### 7.3 Redirect (D2)

Decision: replace `counts/page.tsx` with a config-level redirect.

```ts
// modules/frontend/next.config.ts
async redirects() {
  return [{ source: "/counts", destination: "/insights/balance", permanent: false }];
}
```

Why this is the most efficient route:

- It resolves in the routing layer **before Proxy and before any render**. Today's page-level `redirect()` boots a server component, rebuilds the query by hand, and renders nothing.
- Query values pass through automatically (documented behavior), so `?item_id=…&alerts=1` survives without code.
- It goes in one hop straight to the final destination. The old chain `/counts` → `/` → (scroll to report) disappears.
- `permanent: false` (307) for one release while the IA settles, then `true` (308) so browsers cache it.
- The name `/counts` collides with the inventory **Counts** concept. Retiring it as a route removes the ambiguity.
- The destination still enforces ACL. Users without Balance access land on the standard access-denied panel with guidance, not a dead page.

### 7.4 Landing

After tenant selection, the BFF reads `landing_route_by_role` and sends a director to `/insights`. It falls back to `/` when the route is disabled or the user lacks access.

## 8. Alert triage, guidance, and actions

### 8.1 Status model and ordering

Statuses stay exactly `within`, `above`, `below`, `insufficient_history`. Ordering: `above` before `below`, then relative distance outside the band, then site code, then item code. Management alerts reuse the same row shape with `kind` ∈ {`band`, `excess`, `at_risk`, `stock_out`, `ppv`, `lead_time`, `waste_rate`, `expiring`} and `threshold_provenance`.

### 8.2 Guidance copy

Final copy after five review passes (§9.3). The `es_LATAM` copy uses `tú`, matching `content/help/es_LATAM.ts` and `i18n/messages/es_LATAM.ts`. Status names match the existing UI: `Sobre la banda`, `Bajo la banda`, `Dentro de la banda`, `Historial insuficiente`.

| Key                          | EN                                                                                                                                        | es_LATAM                                                                                                                                                 |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ordered.above`              | Ordered more than usual this period. Check for duplicate or oversized purchase orders before more arrive.                                 | Se pidió más de lo habitual en este periodo. Revisa si hay órdenes de compra duplicadas o demasiado grandes antes de que llegue más.                     |
| `ordered.below`              | Ordered less than usual last period. Confirm whether demand dropped or an order was missed.                                               | Se pidió menos de lo habitual el periodo pasado. Confirma si bajó la demanda o si faltó una orden.                                                       |
| `received.above`             | Received more than usual. Look for duplicate receipts or an over-receipt against the order.                                               | Se recibió más de lo habitual. Busca recepciones duplicadas o una sobrerrecepción contra la orden.                                                       |
| `received.below`             | Received less than usual last period. Check open purchase orders and pending transfers to this site.                                      | Se recibió menos de lo habitual el periodo pasado. Revisa las órdenes de compra abiertas y las transferencias pendientes hacia este sitio.               |
| `consumed.above`             | Consumption is above its usual range. Check that treatments and feed use were recorded correctly, and whether a health event explains it. | El consumo está sobre su rango habitual. Verifica que los tratamientos y el uso de alimento estén bien registrados, y si un evento sanitario lo explica. |
| `consumed.below`             | Consumption was below its usual range last period. Look for unrecorded use or a count that needs adjusting.                               | El consumo estuvo bajo su rango habitual el periodo pasado. Busca usos sin registrar o un conteo que necesite ajuste.                                    |
| `insufficient_history`       | Not enough closed periods for a baseline yet. Alerts start after {lookback} closed {granularity} periods.                                 | Aún no hay suficientes periodos cerrados para calcular el promedio. Las alertas empiezan después de {lookback} periodos {granularity} cerrados.          |
| `insufficient_history.admin` | To get alerts sooner, shorten the lookback in the balance window settings.                                                                | Para recibir alertas antes, acorta el número de periodos en la ventana de alertas.                                                                       |
| `period.current.note`        | While a period is open, only above-band alerts are raised. Below-band alerts appear once the period closes.                               | Mientras un periodo está abierto, solo se generan alertas sobre la banda. Las alertas bajo la banda aparecen cuando el periodo cierra.                   |
| `excess`                     | {cover} days of cover, above the {max}-day limit. About {value} is tied up beyond need. Pause or shrink the next order.                   | {cover} días de cobertura, sobre el límite de {max} días. Unos {value} están inmovilizados de más. Pausa o reduce el próximo pedido.                     |
| `at_risk`                    | Only {cover} days of cover left, below the {min}-day minimum. Order or transfer before it runs out.                                       | Solo quedan {cover} días de cobertura, bajo el mínimo de {min} días. Pide o transfiere antes de que se agote.                                            |
| `stock_out`                  | Out of stock while still in use. Transfer from another site or place an order.                                                            | Sin existencias y con uso reciente. Transfiere desde otro sitio o haz un pedido.                                                                         |
| `ppv`                        | Paid {delta} per {uom} above the agreed price on {count} receipts. Raise it with the supplier.                                            | Se pagó {delta} por {uom} sobre el precio acordado en {count} recepciones. Plantéalo con el proveedor.                                                   |
| `lead_time`                  | Deliveries take {actual} days against a planned {planned}. Update the stock policy or review the supplier.                                | Las entregas tardan {actual} días frente a {planned} planificados. Actualiza la política de existencias o revisa al proveedor.                           |
| `waste_rate`                 | Waste is {rate} of use, above the {target} target. Review waste reasons for this scope.                                                   | El desperdicio es {rate} del uso, sobre la meta de {target}. Revisa los motivos de desperdicio en este alcance.                                          |
| `expiring`                   | {value} expires within {days} days. Use it first, transfer it, or arrange a return.                                                       | {value} vence en {days} días o menos. Úsalo primero, transfiérelo o gestiona una devolución.                                                             |

### 8.3 Deep links (≤ 2 clicks, filter context preserved)

Links are built client-side and gated by `moduleAccessDecision`. A disabled module renders explanation text, never a dead link.

Today only `/` and `/procurement` read query params (`tab`, `pr_status`). Phase 3 adds URL-seeded initial filters to `procurement/ProcurementClient.tsx` (`item_id`, `site_id`, `supplier_id`, `status`), `ledger/*` (`item_id`, `site_id`, `barn_id`, `movement_type`, `from`, `to`), `transfers/*` (`source_site_id`, `destination_site_id`, `item_id`), `stock/consume` (`item_id`), `replenishment/*` (`item_id`), and `catalog` (`item_class`, `supplier_id`). The params are read once on mount and only when present, so default behavior is unchanged.

| Alert kind                     | Primary                                                                             | Secondary                                       |
| ------------------------------ | ----------------------------------------------------------------------------------- | ----------------------------------------------- |
| `ordered.*`                    | `/procurement?tab=orders&item_id&site_id&status=open`                               | `/catalog/items/{id}`                           |
| `received.below`               | `/procurement?tab=orders&item_id&site_id&status=CONFIRMED,PARTIALLY_RECEIVED`       | `/transfers?destination_site_id&item_id`        |
| `received.above`               | `/ledger?item_id&site_id&movement_type=receipt&from&to`                             | `/procurement?tab=orders&item_id`               |
| `consumed.*`                   | `/ledger?item_id&site_id&movement_type=consumption&from&to`                         | `/stock/consume?item_id`                        |
| `excess`                       | `/procurement?tab=orders&item_id&site_id&status=open` (pause or shrink open orders) | `/transfers?source_site_id&item_id` (rebalance) |
| `at_risk`, `stock_out`         | `/transfers?destination_site_id&item_id`                                            | `/procurement?tab=requests&item_id`             |
| `ppv`, `lead_time`             | `/insights/purchasing?supplier_id&item_id`                                          | `/suppliers/{id}`                               |
| `waste_rate`                   | `/ledger?movement_type=waste&barn_id&from&to`                                       | `/insights/waste?barn_id`                       |
| `expiring`                     | `/transfers?item_id&source_site_id`                                                 | `/stock/consume?item_id`                        |
| any (replenishment on)         | `/replenishment?item_id`                                                            | —                                               |
| `insufficient_history` (admin) | `/admin#balance_window`                                                             | —                                               |

## 9. Test strategy

### 9.1 Automated

| Layer                                              | Tests                                                                                                                                                                                                                                                                                                               |
| -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Domain                                             | `resolve_scope`: OR within dimension, AND across, barn implies site, narrowing only, empty → fail closed. `resolve_setting`: precedence and provenance for every overridable key; range validation. Cover math: zero ADD, policy basis fallback, excess quantity. PPV same-currency only. Band unchanged.           |
| Application                                        | Each Insights handler: scope applied to every SQL path; cost fields omitted without permission; `INSIGHTS_SCOPE_FORBIDDEN` on explicit out-of-scope filter; `insights_max_range_days` enforced (`422 INSIGHTS_RANGE_TOO_LARGE`). Tracking handler: `site_ids` restricts `period_totals` and `first_activity_dates`. |
| Persistence                                        | Lot costing joins (consumption, waste, adjustment → receipt leg); barn and stage grouping; site-local bucketing across two timezones; mixed currency stays grouped; corrections net out.                                                                                                                            |
| API / contract                                     | Schemas, pagination, error mapping, `scope_summary`, OpenAPI snapshot `tests/contracts/openapi.v1.json`; settings `PATCH` with `Idempotency-Key`; override create/revoke with `expected_version`.                                                                                                                   |
| Architecture                                       | New domain modules import no framework; authorization helpers do not read `role_codes`.                                                                                                                                                                                                                             |
| Worker                                             | `lot_expiry_scan` uses `expiry_scan_within_days` per tenant.                                                                                                                                                                                                                                                        |
| Frontend unit (`npm run test:unit`)                | Guidance key resolution; action builder hides disabled modules; URL ⇄ filter state round trip; money hidden without permission; provenance labels.                                                                                                                                                                  |
| Frontend e2e (Playwright, `modules/frontend/e2e/`) | Director lands on `/insights`; restricted user sees only Barn 2; `/counts?item_id=x` → `/insights/balance?item_id=x` with 307; EN and `es_LATAM` render every key; ≤ 2 clicks from an alert to Procurement with filters applied.                                                                                    |
| Help integrity                                     | The existing locale-completeness check covers new pages, anchors, and glossary terms. Add a test that every KPI code in the settings catalog has a help entry in both locales.                                                                                                                                      |

### 9.2 Seed stories

`utils/seed_balance_demo.py` and `utils/seed_ops_demo.py` gain:

- Two sites in different timezones, two barns each, two production stages.
- Product X overbought at Site North (excess > 90 days).
- Product Y at risk at Site South.
- A supplier with PPV +6% and lead time 2× policy.
- A waste spike with reasons in Barn 2.
- Medical lots expiring in 20, 45, and 80 days.
- One product with a band override (±10%) to prove provenance.
- Two currencies on one product.
- A restricted user (Barn 2, medical only) and a director in tenant mode.

A pytest runs the seeds on the test DB and asserts the overview totals.

### 9.3 Copy review passes (D6)

| Pass | Focus                                      | Changes made                                                                                                                                                                                                                      |
| ---- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | Terminology alignment with shipped strings | `es_LATAM`: "período" → "periodo"; "por encima/por debajo de la banda" → "sobre/bajo la banda"; "ventana de balance" → "ventana de alertas" (matches `windowTenant`); "ordenó" → "pidió" (matches "lo pedido" in help).           |
| 2    | Register                                   | All `es_LATAM` copy changed from `usted` to `tú` (`Revisa`, `Confirma`, `Busca`) to match the help center ("Tu página de inicio") and UI. This corrects the earlier draft's claim that the product uses `usted`.                  |
| 3    | Domain accuracy                            | Below-band copy says "last period" in both locales (closed-period rule). Insufficient history says "closed periods" (history is truncated at first activity). The excess copy states the limit used.                              |
| 4    | Actionability and length                   | Every message is two sentences at most and ends with a verb-first action. "Consider…" was removed.                                                                                                                                |
| 5    | Management tone and money                  | Money placeholders use `{value}` formatted by locale and currency. No blame language. "Raise it with the supplier" / "Plantéalo con el proveedor" replaces "Dispute". Help center wording cross-checked against the manual draft. |

Further passes happen with the product owner before merge. The table in §8.2 is the source of truth until then.

## 10. Benchmark plan

Representative tenant: 5 sites × 4 barns × 50 bins, 300 items, 24 months, 500,000 `input_transaction` rows (hottest item-bin ≈ 10k, matching the existing SLO fixture), 5,000 PO lines, 20,000 lots.

| Read                                 | Scope                                | Target p95                                                               | Method                                                  |
| ------------------------------------ | ------------------------------------ | ------------------------------------------------------------------------ | ------------------------------------------------------- |
| `/v1/insights/overview`              | tenant, 3 months                     | < 1,000 ms                                                               | persistence test, 50 iterations, `QueryLatencyRecorder` |
| `/v1/insights/purchasing`            | tenant, 12 months, group by supplier | < 1,000 ms                                                               | same                                                    |
| `/v1/insights/stock` (value + cover) | one site, as of now                  | < 500 ms                                                                 | same                                                    |
| `/v1/insights/stock`                 | tenant, group by barn                | < 1,200 ms                                                               | same                                                    |
| `/v1/insights/waste`                 | tenant, 12 months                    | < 800 ms                                                                 | same                                                    |
| `/v1/insights/expiry`                | tenant                               | < 500 ms                                                                 | same                                                    |
| `/v1/consumption-tracking/summary`   | tenant                               | < 750 ms                                                                 | same                                                    |
| Payload                              | any                                  | < 300 KB                                                                 | API test                                                |
| `EXPLAIN`                            | lot-cost join                        | uses `ix_input_txn_receipt_lot_cost`; no seq scan on `input_transaction` | plan assertion                                          |

### 10.1 How to run it

`modules/backend/tests/persistence/test_insights_benchmark.py` builds the fixture with `generate_series` in its own Postgres container and calls every read through the HTTP API (auth, scope, settings, SQL, JSON). It is opt-in because the fixture takes about a minute:

```bash
cd modules/backend
INSIGHTS_BENCHMARK=1 ../../.venv/bin/python -m pytest tests/persistence/test_insights_benchmark.py -s --no-cov -p no:cacheprovider
```

| Variable                        | Effect                                                                                             |
| ------------------------------- | -------------------------------------------------------------------------------------------------- |
| `INSIGHTS_BENCHMARK_ITERATIONS` | Iterations per read after warm-up (default 50).                                                    |
| `INSIGHTS_BENCHMARK_ONLY`       | Comma-separated substrings of read names; runs only those.                                         |
| `INSIGHTS_BENCHMARK_PROFILE=1`  | Adds the slowest SQL statements (mean ≥ 8 ms, with call counts) and Python hotspots to the report. |

Run it on a quiet host. p95 under heavy CPU contention (a load average far above the core count, swap in use) is dominated by scheduling noise and says nothing about the queries. Compare the median and the statement profile before changing a query.

### 10.2 Design decisions the benchmark forced

These differ from the first design and are shipped:

- **One balance pass per request.** `SqlAlchemyInsightsQuery._ensure_balances` builds a transaction-local temp table `insight_balance` (`ON COMMIT DROP`, then `ANALYZE`) of non-zero balances by `(item, bin, lot)` as of the requested instant. Stock on hand, lot balances and expiry roll-ups all read it, so the ledger is scanned once per request, not once per figure.
- **Expiry is counted in SQL.** `expiry_rollups` returns bucket counts and values. The per-lot list is fetched only for the Expiry page (`with_lots=True`). The overview asks for roll-ups only.
- **Tracking summary keeps no history.** `summarize` evaluates rows without building per-period history tuples.
- **Read transactions run with `jit = off` and `work_mem = 32MB`** (`tune_read_transaction`). JIT compilation cost more than it saved on these short queries.
- **A covering balance index was tried twice and does not help.** Do not add it.
- **Lot-cost index** is `ix_input_txn_receipt_lot_cost` (migration 0085), a partial index over receipt legs, not the broader `(tenant_id, lot_id)` index named in the first draft.

### 10.2.1 Results (500,000 legs, 50 iterations, p95 in ms)

Measured on a developer laptop (8 cores shared with the OS, a corporate endpoint agent, a browser, and Docker). The host was never idle: macOS background jobs held the load average between 11 and 70 during every run, and the same code swung by up to 40% between runs (the `purchasing` read, which no change touched, went from 275 to 379 ms). Treat the numbers as an upper bound, and gate the merge on a quiet runner.

| Read                              | Original target | Shipped target | Run A (load ≈ 12) | Run B (load ≈ 30) | Run C (quietest) |
| --------------------------------- | --------------- | -------------- | ----------------- | ----------------- | ---------------- |
| overview, tenant, 3 months        | 800             | 1,000          | 885               | 893 / 1,235       | 752              |
| purchasing, 12 months by supplier | 1,000           | 1,000          | 275               | 379               | 185              |
| stock, one site                   | 500             | 500            | 430               | 501               | 235              |
| stock, tenant by barn             | 1,200           | 1,200          | 685               | 885               | 501              |
| waste, tenant, 12 months          | 800             | 800            | 446               | 803               | 319              |
| expiry, tenant                    | 400             | 500            | 403               | 482 / 543         | 280              |
| tracking summary, tenant          | 500             | 750            | 677               | 684 / 818         | 508              |

All seven reads pass the shipped targets in run C (the final confirmation run, `3 passed`). Run C is the best the laptop produced, about 35–50% faster than run A on the same code, so quiet-runner numbers should land near it.

Payload is well under the 300 KB cap (largest read 63.5 KB). Where the time goes (profile at load 12):

- **overview** (637 ms of SQL, 24 statements): the lot-cost group-by over the legs (195 ms), building the balance temp table (155 ms), the expiry roll-up (89 ms), excess and stock-out (70 ms), waste (48 ms).
- **tracking summary** (410 ms of SQL): first activity per item and place, one ledger scan (171 ms), period totals for the lookback (134 ms), the band-row catalog join (39 ms), transfer first-activity (28 ms).

A real planner defect was found and fixed along the way. The first-activity statement joined the per-bin aggregate to the place tables on `tenant_id` alone, and `EXPLAIN` showed a 600,000-row intermediate and 1.8 million buffer hits. A constant `tenant_id` predicate on the aggregate now keeps the planner from treating that equality as a join. It did not move the measured p95, so the remaining cost is the ledger scan itself.

Decision (owner, 2026-11-06): overview, expiry and the tracking summary targets were relaxed to the values in the table above, after the measurements here. The original targets were 800, 400 and 500 ms. Overview and tracking summary were over on this host (885 and 677 ms at load ≈ 12). Expiry was at 403 ms and 482–543 ms in noisier runs, so it moved to 500 ms with them. Re-run the benchmark on a quiet runner before the PR merges; if the relaxed targets leave a lot of headroom there, tighten them. The response cache (mitigation 4) was not approved and is not built.

### 10.3 Deviations from the first draft of this document

| Topic                 | First draft                      | Shipped                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| --------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Tracking granularity  | Overridable per scope            | `tracking_granularity` stays a tenant setting only (`PATCH /v1/tenant/settings`). A different bucket size per site would make periods incomparable across sites on one screen.                                                                                                                                                                                                                                                                                                                                                                                                             |
| Cover parameters      | `min_days` / `max_days`          | Query parameters are `cover_min_days` and `cover_max_days` (settings keys of the same name), so a scenario is named like the setting it overrides.                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Corrections           | Not specified                    | Correction legs are excluded from period consumption and waste, and net out in the period of the original movement.                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Tenant-level values   | A column per setting on `tenant` | A tenant-wide value is the widest row in `configuration_override` (`scope_kind = 'tenant'`, migration 0084), with the same versioning and revoke history as narrower rows. The exception is the balance-band settings (`tracking_lookback_periods`, `tracking_tolerance_mode`, `tracking_tolerance_value`): they are `tenant_managed`, their tenant value stays in the tenant settings row (`PATCH /v1/tenant/settings`), and `PUT /v1/insights/settings/overrides` refuses `level: tenant` for them. Only site, class and item overrides of those are stored in `configuration_override`. |
| Tracking scope change | Not called out                   | Single-site approvers now see only the sites their grants reach (Phase 1). This is a behaviour change and needs a release note, see below.                                                                                                                                                                                                                                                                                                                                                                                                                                                 |

### 10.4 Release note: Consumption tracking is now scoped to the caller

`GET /v1/consumption-tracking` previously returned every site in the tenant to any caller with balance access. It now returns only the sites reachable through the caller's live grants, narrowed further by their Insights scope rules. Callers without balance access receive an empty list. An explicit `site_id` outside the caller's scope returns `403 INSIGHTS_SCOPE_FORBIDDEN`. Tenant administrators and users in `tenant` scope mode are unaffected. Tell single-site approvers that their balance screen may now show fewer sites than before. A tenant administrator can widen a user's reach by granting the role on more sites, or through `PUT /v1/insights/scope/{user_id}` (the Admin Scope tile arrives in Phase 4).

Pass/fail: Phase 2 cannot merge with a red target. Mitigations, in order:

1. Reversible Alembic index revisions: `(tenant_id, movement_type, occurred_at)` and `(tenant_id, bin_id, item_id)`.
2. Tighter `insights_max_range_days`.
3. A server-side statement timeout that returns `422 INSIGHTS_RANGE_TOO_LARGE` with guidance.
4. A per-process, non-persisted response cache keyed by (tenant, scope hash, params, latest ledger id) with a TTL of 60 s or less. This needs explicit owner approval because it adds staleness.

Persisted KPI tables and `read_model_stock_on_hand` are not mitigations for displayed numbers.

## 11. Phased implementation plan

| Phase                                       | Scope                                                                                                                                                                                                                                                                                                                                                | Main files                                                                                                                                                                                                                       | Risks, caveats, workarounds                                                                                                                                                              |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0 Contract                                  | Update issue (§0.1). Confirm one receipt leg per lot. Confirm whether ledger `quantity_uom` always equals `base_uom`. Enumerate URL params per target screen. Lock copy.                                                                                                                                                                             | issue #144, this doc                                                                                                                                                                                                             | If a lot can have several receipt legs, lot cost becomes the quantity-weighted average of its receipt legs (still derived).                                                              |
| 1 Security, scope, configuration foundation | Permissions and `director` role. `insights_user_scope`, `insights_scope_rule`, `configuration_override`, `insights_saved_view` tables (reversible migrations, config only). Pure `resolve_scope` and `resolve_setting`. Horizon on `GET /v1/consumption-tracking`. Tenant setting columns move to the phase that reads them. **Implemented (#146).** | `domain/identity/permissions.py`, `domain/insights/scope.py`, `domain/configuration/resolve.py`, `alembic/versions/*`, `routers/tenant_settings.py`, `routers/consumption_tracking.py`, `use_cases/list_consumption_tracking.py` | Behavior change for single-site approvers, covered by a release note. Keep schema and data migrations separate (`strategy.md`).                                                          |
| 2 Insights read API                         | `/v1/insights/{overview,purchasing,stock,waste,expiry}` with shared dimension params (incl. `currency`). `/v1/consumption-tracking/summary`. `group_by=barn` on tracking (ordered = site only). Settings and override CRUD. Scope admin API. **Implemented (#147);** supplier lead time / fill rate / fragmentation stay Phase 3 per §4.2.           | `application/ports/insights.py`, `application/use_cases/insights_*.py`, `infrastructure/persistence/repositories/insights.py`, `presentation/api/routers/insights.py`, `schemas/insights.py`, `deps.py`                          | Lot-cost join cost is gated by benchmarks. Barn grain for `received` counts intra-site `transfer_in` from another barn, which differs from site grain by design; the manual explains it. |
| 3 Frontend                                  | Insights pages and shared filter bar. Panel refresh. Move Balance to `/insights/balance`. `next.config` redirect. URL-seeded filters on target screens. Landing by role. Saved views.                                                                                                                                                                | `app/(app)/insights/**`, `HomeClient.tsx`, `next.config.ts`, delete `counts/page.tsx`, target screens per §8.3, `lib/modules.ts`, `lib/types.ts`, `i18n/messages/*`                                                              | Keep `TrackingClient` behavior identical after the move. Money columns are hidden, not blank, without permission.                                                                        |
| 4 Admin console                             | Insights tile (modules, KPI catalog, defaults, landing). Scope tile (mode and rules per user, with a "preview as user" scope summary). Balance window tile with overrides. Cover, waste, price, and supplier thresholds with overrides.                                                                                                              | `app/(app)/admin/**`                                                                                                                                                                                                             | Show provenance and a "what changes" preview before save.                                                                                                                                |
| 5 Expiry (D4)                               | Expiry tile behind the compliance flag. Worker reads settings. `/insights/expiry`. Expiring alerts on the Panel when enabled.                                                                                                                                                                                                                        | `workers/lot_expiry_scan.py`, admin, insights                                                                                                                                                                                    | Feed lots without an expiry date are reported as "no expiry recorded", not omitted.                                                                                                      |
| 6 Seeds, manual, docs, benchmarks           | Seed stories (§9.2). Manual in both locales (companion doc → `content/help/*.ts` at the same commit as the UI). `architecture.md` HTTP surface and §9. `slo.md` targets. Persistence p95 tests.                                                                                                                                                      | `utils/*`, `content/help/*`, `src/lib/modules.ts` `HELP_ANCHORS`, `docs/*`, `tests/persistence/*`                                                                                                                                | Help must describe shipped UX only. Land each manual section with its feature, not ahead of it.                                                                                          |
| 7 Optional                                  | Reporting currency + `fx_rate`. Turnover. CSV export (`insights.export`). Shared saved views across tenant. Configuration export/import as JSON for multi-tenant templates.                                                                                                                                                                          | —                                                                                                                                                                                                                                | FX rates are reference facts entered by admins, dated and append-only.                                                                                                                   |

## 12. Traceability

| Acceptance criterion (issue) or decision                       | Where                                                                       |
| -------------------------------------------------------------- | --------------------------------------------------------------------------- |
| AC1 alert counts + triage with guidance                        | §4.3 Panel strip, §8                                                        |
| AC2 situation beyond a bin, grain locked                       | §4.1 (site and barn; PO KPIs site-only), `/insights/stock`, Panel situation |
| AC3 in-UI help matches help center                             | §9.1 help-integrity test; companion manual                                  |
| AC4 ≤ 2 clicks with filter context                             | §8.3                                                                        |
| AC5 admin reaches configuration; non-admins get an explanation | §7.1 admin anchors; manual `dashboard#balance-window`, `insights#settings`  |
| AC6 derived only, no balance columns                           | §1, §5.1, §10 mitigations                                                   |
| AC7 EN + `es_LATAM`, ACL and flags                             | §6, §8.2, companion manual                                                  |
| AC8 tests + multi-date seeds                                   | §9                                                                          |
| D1–D7                                                          | §0 and the sections each row cites                                          |

## Appendix — candidate standing rules

Promote to `.cursor/rules` if the team agrees:

- KPI and dashboard reads derive from ledger, PO, lot, and policy facts at request time. `read_model_*` tables never supply a displayed number.
- Every site-scoped read reloads grants and applies the data-scope predicate in the handler. Frontend role checks are display-only.
- Every configurable threshold resolves through `resolve_setting` and is shown with its provenance.
- Money is never summed across currencies without an explicit FX rule.
- Every alert shown in the UI carries guidance and an action, or an explanation of why there is none.
- Manual content lands in the same change as the UI it describes, in both locales.
