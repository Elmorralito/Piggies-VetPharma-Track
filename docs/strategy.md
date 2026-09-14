# VetPharma Track — Delivery Strategy

## Outcome

Deliver a standalone inventory backend whose database prevents silent stock corruption and whose application layer enforces operational and veterinary compliance rules. Work is organized into two milestones on [Project 3, view 1](https://github.com/users/Elmorralito/projects/3/views/1).

## Milestones

### M1 — Data model

Defines the conceptual and physical PostgreSQL model, relationships, constraints, audit fields, indexes, tenant isolation, append-only permissions, and reversible Alembic migrations. It includes an ERD ([`docs/erd.md`](erd.md)) and migration tests but no application services.

Suggested order:

1. Tenant, identity, role, and hierarchical location foundations.
2. Catalog, item subtypes, units, and conversion snapshots.
3. Rations, ingredient lines, mill batches, and bin traceability.
4. Supplier, purchase order, lines, partial receipts, and inventory lots.
5. Append-only ledger and derived-balance query structures.
6. Transfer, count, replenishment, VFD, treatment, and outbox records.
7. Database invariants, row-level security, indexes, and migration verification.

### M2 — Application / backend layer

Builds a Python/FastAPI hexagonal application around M1: use cases, ports, adapters, HTTP contracts, auth, tenant context, transaction boundaries, idempotency, concurrency controls, background work, reporting, observability, and tests.

Suggested order:

1. FastAPI boundary, owned authentication, tenant/site authorization, dependency injection, and Unit of Work.
2. Catalog, procurement, lot, and ledger use cases.
3. FEFO consumption with row locks and idempotent writes.
4. VFD validity, dose locking, withdrawal derivation, and evidence reconstruction.
5. Atomic transfers and count reconciliation.
6. Replenishment approval with optimistic locking.
7. Outbox relay, expiry/policy workers, read models, KPI queries, and production hardening.

## Architecture Rules

- Use Hexagonal/Clean Architecture. Dependencies point inward.
- Keep the domain pure Python with no FastAPI, Pydantic, SQLAlchemy, Redis, or broker imports.
- API routers parse and serialize only; application handlers orchestrate one use case.
- Define application ports with typed protocols and inject adapters.
- Execute each command in one Unit of Work.
- Use PostgreSQL row locking for FEFO and VFD dose races and optimistic versioning for approvals.
- Keep `input_transaction` append-only at both application and database-role levels.
- Derive balances, PO status, dose totals, withdrawal status, and KPIs from source facts.
- Require `Idempotency-Key` on state-changing calls; reject a key reused with a different payload.
- Write domain events to an outbox in the same transaction as state changes.
- Use Pydantic v2 at the boundary and a standard error shape: `error_code`, `message`, `details`.
- Reserve `403` for authorization/compliance gates, `409` for state/version conflicts, and `422` for validation or domain constraints.
- Version all schema changes with reversible Alembic migrations; do not mix schema and data migrations.

## Risk-Ordered Delivery

The implementation order follows blast radius:

1. **Foundation:** tenant isolation and location ownership.
2. **Ledger:** immutable source of truth, receiving, FEFO, and derived stock.
3. **Compliance:** VFD validity, dose limits, and withdrawal evidence.
4. **Operational integrity:** paired transfers and counts.
5. **Optimization:** replenishment and reporting.

M2 work may begin against reviewed M1 contracts, but an issue must state which M1 schema it depends on.

## Verification Gates

- Architecture tests prevent framework imports in the domain.
- Domain tests cover FEFO, signed quantities, VFD limits, withdrawal dates, transfer pairing, and approval state transitions.
- PostgreSQL integration tests cover rollback, row locks, tenant leakage, append-only privileges, and Alembic upgrades/downgrades.
- Contract tests cover Pydantic validation, response schemas, pagination, and error mapping.
- Concurrency tests prove that FEFO stock, VFD dose limits, and approvals cannot be oversubscribed.
- Fault-injection tests prove lot+receipt, multi-lot consumption, and paired transfer writes roll back completely.
- Evidence-reconstruction tests answer historical VFD and withdrawal questions from stored facts alone.
- Performance tests enforce the targets recorded in the backlog.

## Decisions Required Before Implementation

These are explicit discovery issues, not assumptions:

- Whether overlapping VFDs for the same group and product are prohibited or explicitly selected. **v1 default (DEC-1):** explicit `vfd_id` required; no auto-pick.
- Whether dose limits apply to a stable group or individual animals when membership changes. **v1 default (DEC-2):** stable `vfd.animal_group_id`; animal-level attribution out of v1.
- Whether exactly reaching `dose_limit` is permitted. **v1 default (DEC-3):** exact equality is legal (`>` rejects).
- Whether over-receipt is blocked or recorded as an exception.
- Whether unsolicited/off-PO receipts are allowed and how their cost is established.
- Whether feed bins may contain more than one product at a time.
- Whether VFD changes create immutable versions or tracked amendments; versioning is recommended. **v1 default (DEC-7):** immutable versions + `revoked_at`.

## V1 Non-Goals

- Frontend or mobile applications.
- Carrier APIs and logistics state machines.
- ML-based forecasting.
- Full animal-health records.
- Premature microservices, Kafka, Redis, or read replicas.
- Persisted “safe to ship” or stock-balance flags.
- Vendor-specific sensor columns in the core schema; extensions use validated metadata.

## Ontology Maintenance

For every accepted requirement:

1. Add or update its canonical term and invariant in `context.md`.
2. Add one testable issue to the repository with `type:requirement`, milestone, domain, and repository labels.
3. Add the issue to Project 3 so it appears in view 1.
4. Record unresolved business rules as `type:decision`, then link dependent implementation issues.
5. Update the issue manifest until GitHub creation succeeds; afterward GitHub is the execution source of truth.

The complete requirement mapping and acceptance summaries are in [github-backlog.md](github-backlog.md).
