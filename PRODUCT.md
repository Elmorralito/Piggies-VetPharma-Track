# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary operators are people inside **Agroinversiones RB SAS** (Colombia) pig breeding and grow-finish operations, working in a multi-skill, bilingual (en_US / es_LATAM) environment:

- **Barn staff** — record receipts, consumption, waste, transfers, and counts at the working location.
- **Inventory managers** — catalog, suppliers, purchasing, locations, stock policies, and site grants.
- **Approvers** — approve replenishment and purchase requests within assigned sites.
- **Veterinarians / compliance** — VFDs, dose limits, withdrawal evidence.
- **Tenant admins** — org settings, users, access requests, modules.

Technical fluency ranges from amateur to technician across specialties; the product must stay usable without assuming deep IT or pharmacy jargon.

**Go-to-market path (confirmed):** start as a **lab / single-tenant** experiment for AgroRB operations → expand to **multi-tenant** for internal orgs/sites → if successful, pursue **external SaaS** for other pig-farm customers. Design and copy must not invent external customers or market claims until that phase is real.

## Product Purpose

**VetPharma Track** is a multi-tenant inventory system of record for feed, medications, vaccines, and supplies across the pig lifecycle (`gilt intake → farrow → wean → grow-finish → load`).

Success means: every stock movement is an append-only ledger fact (on-hand is derived, never hand-edited); FEFO and VFD rules are enforceable; tenants and site-scoped roles fail closed; barn and office staff can complete daily work without spreadsheet workarounds.

## Positioning

Neighboring farm ERPs or spreadsheets can store balances; VetPharma Track’s durable claim is **compliance-grade stock truth**: immutable signed ledger + live site-scoped authorization + regulated medical/VFD gates so “someone fixed the number” is not a credible story to an auditor.

## Operating Context

- Workbench in the browser (Next.js BFF + FastAPI); JWT in httpOnly cookie; Cognito for public portal identity with owned tenant JWT after selection.
- Physical hierarchy: `site → barn → pen → bin`; working location scopes search and stock actions.
- Workflows: catalog & suppliers, purchase requests/orders & receiving, consume (FEFO/VFD), transfers, counts, replenishment, compliance, feed mill, admin/settings.
- Lab/public deploy via Helm; local Compose for development. Identity invite/offboard via Cognito platform principal for allowlisted tenants.

## Capabilities and Constraints

**Capabilities (in product):** catalog (including reference products / supplier items), procurement and receipts, append-only ledger, FEFO, transfers, counts, replenishment with human approval, VFD compliance, multi-tenant RLS, site-scoped roles, bilingual help/manual, org module toggles.

**Constraints:** IdP does not create tenants, users, or grants — admins provision `app_user` + roles. Stock balances are never writable columns. Soft-deactivate, not hard-delete, for catalog identity. Idempotency keys on mutations. Public cutover uses Cognito; Cognito `AdminCreateUser` invites are allowlisted by tenant slug (admin tenant only in public config).

**Undecided / later:** external SaaS packaging and pricing; machine-learning forecasting; animal EHR; carrier integrations (explicitly out of initial scope in domain docs).

## Brand Commitments

- **Product name:** VetPharma Track
- **Parent / eyebrow:** AgroRB
- **Legal entity:** Agroinversiones RB SAS (Colombia)
- **Voice:** professional and clear for mixed skill levels — not overly technical; avoid insider jargon without plain-language support (help/glossary).
- **Locales:** en_US and es_LATAM as first-class.
- **Logo / mark:** official **Wink** mark (Working Teal squircle + dissolving cross) and horizontal lockups — shipped under `modules/frontend/public/brand/`, favicon ladder, and `docs/brand/`. Do not invent alternate marks.
- **Slogans (brand sheet):** en — “Every dose accounted for. Allegedly.” · es — “Cada dosis contada. Supuestamente.”

## Evidence on Hand

- Domain and architecture: `docs/context.md`, `docs/architecture.md`, `docs/erd.md`, `README.md`
- In-app bilingual help and glossary under `modules/frontend/src/content/help/`
- Live workbench UI under `modules/frontend` (farm-ops palette in `globals.css`)
- Brand sheet + Wink mark/lockups under `docs/brand/` and `modules/frontend/public/brand/`
- No customer testimonials, case studies, or marketing photography on hand — do not fabricate them.

## Product Principles

1. **Ledger is truth** — never offer editable on-hand balances; every quantity change is a signed movement.
2. **Fail closed on trust** — tenancy, site grants, VFD/FEFO, and auth gates prefer refusal over silent looseness.
3. **Wide skill band** — UI and copy stay professional and plain enough for barn through compliance users.
4. **Honesty about stage** — lab → multi-tenant → possible SaaS; do not imply external customers that do not exist; use only the shipped Wink brand assets.
5. **Bilingual parity** — Spanish and English are product surfaces, not afterthoughts.

## Accessibility & Inclusion

**Target: WCAG 2.2 Level AA** for the web workbench. Keyboard operation, visible focus, labeled controls, contrast, and usable errors/forms are required for future UI work; bilingual content should remain comprehensible across the confirmed skill range.
