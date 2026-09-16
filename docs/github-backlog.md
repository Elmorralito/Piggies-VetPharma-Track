# GitHub Backlog Manifest

Target repository: `Elmorralito/Piggies-VetPharma-Track`
Target board: [Project 3, view 1](https://github.com/users/Elmorralito/projects/3/views/1)

GitHub milestones are repository objects, not Project-view objects. Create the two milestones on the target repository, assign every issue to one milestone, and add every issue to Project 3; the items will then be available to view 1 and its filters.

## Milestones

| Title                            | Description                                                                                                                                                                            |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M1 — Data model                  | PostgreSQL conceptual/physical model, relationships, constraints, tenant isolation, append-only permissions, indexes, ERD, and reversible Alembic migrations. No application services. |
| M2 — Application / backend layer | Hexagonal Python/FastAPI application, use cases, ports/adapters, API contracts, auth/tenancy, idempotency, FEFO/UoM/VFD orchestration, workers, reporting, and verification.           |

## Labels

Every issue receives `repo:piggies-vetpharma-track`, `type:requirement`, and one of `milestone:data-model` or `milestone:backend`. Add the relevant domain label from:

`domain:identity`, `domain:location`, `domain:catalog`, `domain:feed-mill`, `domain:procurement`, `domain:lots`, `domain:ledger`, `domain:transfers`, `domain:counts`, `domain:replenishment`, `domain:compliance`, `domain:reporting`, `domain:platform`.

Add `invariant` where indicated. Decision issues use `type:decision` instead of `type:requirement`.

## Functional Requirements

| ID     | Issue title                                                 | Milestone | Additional labels                                 | Acceptance summary                                                                                                                                                        |
| ------ | ----------------------------------------------------------- | --------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| FR-1.1 | Enforce tenant ownership across the data model              | M1        | `domain:identity`, `invariant`                    | Every tenant-owned table has non-null `tenant_id`; keys and references cannot cross tenants; migration tests prove isolation constraints.                                 |
| FR-1.2 | Implement owned JWT authentication                          | M2        | `domain:identity`                                 | Issue and validate signed JWTs; reject invalid/expired tokens; inject tenant, user, and role context without an external IdP.                                             |
| FR-1.3 | Model the site-to-bin location hierarchy                    | M1        | `domain:location`                                 | Represent site → barn → pen → bin with valid parent/child rules, tenant ownership, capacity metadata, and hierarchy-query indexes.                                        |
| FR-1.4 | Enforce farm- and site-scoped roles                         | M2        | `domain:identity`, `domain:location`, `invariant` | Authorization evaluates role assignments within farm/site scope and rejects cross-scope approval or dispatch with 403.                                                    |
| FR-2.1 | Model inventory items and subtype extensions                | M1        | `domain:catalog`                                  | Create the canonical `inventory_item` model and one-to-one feed/medical subtype extensions; item class is immutable.                                                      |
| FR-2.2 | Capture regulated medical-product attributes                | M1        | `domain:catalog`, `domain:compliance`             | Medical products store VFD requirement, withdrawal days, schedule, and storage conditions with valid constraints.                                                         |
| FR-2.3 | Model directional per-item UoM conversions                  | M1        | `domain:catalog`, `invariant`                     | Support universal and item-specific directional factors, deterministic precedence, uniqueness, and factor snapshots on transactions.                                      |
| FR-2.4 | Soft-deactivate inventory items                             | M1        | `domain:catalog`, `invariant`                     | Items referenced historically cannot be deleted; active-list access excludes deactivated items by repository default.                                                     |
| FR-2.5 | Model feed rations and versioned ingredient lines           | M1        | `domain:feed-mill`, `domain:catalog`              | Rations have immutable versions and inclusion percentages referencing canonical ingredients; line percentages satisfy the approved total.                                 |
| FR-2.6 | Trace mill batches into barn inventory                      | M1        | `domain:feed-mill`, `domain:ledger`, `invariant`  | Produced feed batches retain ration version, lot, quantity, and production time; transfers/receipts link them to bins without conflating mill production with barn stock. |
| FR-3.1 | Model supplier purchase orders and lines                    | M1        | `domain:procurement`                              | Purchase orders belong to a supplier and destination and contain priced item lines; line state supports cancellation and receiving.                                       |
| FR-3.2 | Receive purchase-order lines into traceable lots            | M2        | `domain:procurement`, `domain:lots`, `invariant`  | A receipt atomically creates a lot and positive ledger entry; medical lots require expiry; actual cost/currency are captured.                                             |
| FR-3.3 | Support partial and repeated PO-line receipts               | M1        | `domain:procurement`                              | Track ordered and received quantities from receipt facts; derive line/PO status; over-receipt is explicit `OVER_RECEIVED` (DEC-4), never clamped.                         |
| FR-4.1 | Derive stock exclusively from the ledger                    | M1        | `domain:ledger`, `invariant`                      | No writable stock/lot balance exists; current and point-in-time balances derive from signed transactions.                                                                 |
| FR-4.2 | Allocate consumption by deterministic FEFO                  | M2        | `domain:lots`, `domain:ledger`, `invariant`       | Select earliest expiry then oldest receipt; span lots atomically; reject insufficient stock; prevent concurrent over-allocation.                                          |
| FR-4.3 | Enforce an append-only signed inventory ledger              | M1        | `domain:ledger`, `invariant`                      | Model all movement types and type-specific required fields; deny application UPDATE/DELETE; corrections are linked offsets.                                               |
| FR-4.4 | Expose derived stock and bin-content queries                | M2        | `domain:ledger`, `domain:reporting`               | Return tenant/location/item stock and multi-item bin contents from ledger facts (DEC-6), with as-of semantics and p95 instrumentation.                                    |
| FR-4.5 | Detect lots nearing expiry                                  | M2        | `domain:lots`, `domain:platform`                  | A resumable scheduled scan emits one deduplicated event per qualifying lot and records job outcomes.                                                                      |
| FR-5.1 | Enforce exactly two ledger legs per completed transfer      | M1        | `domain:transfers`, `domain:ledger`, `invariant`  | A completed transfer references equal-magnitude, opposite-signed source/destination legs for the same item and quantity.                                                  |
| FR-5.2 | Complete stock transfers atomically                         | M2        | `domain:transfers`, `invariant`                   | Both legs and status transition commit in one Unit of Work; injected failure leaves no legs and no completed status.                                                      |
| FR-5.3 | Restrict transfer cancellation by state                     | M2        | `domain:transfers`, `invariant`                   | Only initiated transfers can cancel; complete/cancel are idempotent; invalid transitions return 409.                                                                      |
| FR-6.1 | Model physical counts and derived variances                 | M1        | `domain:counts`, `domain:ledger`                  | Count lines snapshot expected ledger quantity and record counted quantity; variance is derived, not independently editable.                                               |
| FR-6.2 | Reject zero-variance adjustments                            | M2        | `domain:counts`, `invariant`                      | Adjustment returns 422 for zero variance and never writes a no-op ledger entry.                                                                                           |
| FR-6.3 | Make closed inventory counts immutable                      | M2        | `domain:counts`, `invariant`                      | Closing snapshots expected values and locks the count; a second close or line edit returns 409.                                                                           |
| FR-6.4 | Audit inventory adjustments                                 | M1        | `domain:counts`, `domain:ledger`                  | Adjustment facts require reason, approver, actor, source count line, timestamp, and offset relationship where applicable.                                                 |
| FR-7.1 | Derive reorder points from stock-policy inputs              | M1        | `domain:replenishment`, `invariant`               | Store demand, lead-time, and safety-stock inputs; derive reorder point consistently; prohibit direct manual value edits.                                                  |
| FR-7.2 | Protect replenishment approvals with versions               | M2        | `domain:replenishment`, `invariant`               | Approval requires expected version; concurrent stale approval returns 409 `STALE_VERSION`; only one decision persists.                                                    |
| FR-7.3 | Require approval before replenishment dispatch              | M2        | `domain:replenishment`, `invariant`               | Dispatch without an approved decision returns 403 and creates no downstream purchase action.                                                                              |
| FR-7.4 | Generate draft requests on reorder breach                   | M2        | `domain:replenishment`, `domain:platform`         | Hourly evaluation compares derived stock to policy, creates deduplicated drafts, and never auto-approves or dispatches.                                                   |
| FR-8.1 | Hard-block VFD-controlled consumption without authorization | M2        | `domain:compliance`, `domain:ledger`, `invariant` | Require an explicit applicable VFD valid at transaction time; missing, revoked, or expired authorization returns 403 pre-write.                                           |
| FR-8.2 | Enforce VFD dose limits before commit                       | M2        | `domain:compliance`, `domain:ledger`, `invariant` | Derive net consumed dose, lock the accumulator scope, reject excess with 422, and handle corrections without phantom dose.                                                |
| FR-8.3 | Derive withdrawal clearance from treatment facts            | M2        | `domain:compliance`, `invariant`                  | Calculate each treatment clear date in farm-local time and return the latest; compute live without stale cache.                                                           |
| FR-8.4 | Publish VFD expiry and dose-warning events                  | M2        | `domain:compliance`, `domain:platform`            | Scheduled and command paths emit deduplicated, traceable events before configured expiry/dose thresholds.                                                                 |
| FR-9.1 | Make state-changing requests idempotent                     | M2        | `domain:platform`, `invariant`                    | Require `Idempotency-Key`; replay identical response without duplicate writes; reject same key with a different payload.                                                  |
| FR-9.2 | Publish state changes through a transactional outbox        | M1        | `domain:platform`, `invariant`                    | Persist typed event, tenant, aggregate, correlation, payload, and publish state in the same transaction as domain changes.                                                |
| FR-9.3 | Use cursor pagination for collection endpoints              | M2        | `domain:platform`                                 | Stable ordering and opaque cursors support forward pagination without duplicates or gaps under normal concurrent inserts.                                                 |

## Non-Functional Requirements

| ID      | Issue title                                              | Milestone | Additional labels                                 | Acceptance summary                                                                                                                 |
| ------- | -------------------------------------------------------- | --------- | ------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| NFR-1.1 | Structurally prevent stock-balance drift                 | M1        | `domain:ledger`, `invariant`                      | Schema review and tests confirm no mutable balance source competes with the ledger.                                                |
| NFR-1.2 | Guarantee transfer-leg ACID consistency                  | M2        | `domain:transfers`, `invariant`                   | Real-PostgreSQL fault injection proves both legs commit or neither does.                                                           |
| NFR-1.3 | Prevent lost replenishment approvals                     | M2        | `domain:replenishment`, `invariant`               | Concurrent integration test proves one versioned approval wins and one returns 409.                                                |
| NFR-2.1 | Meet stock-on-hand query latency target                  | M1        | `domain:ledger`, `domain:reporting`               | Appropriate ledger indexes and query plan achieve p95 < 200 ms for one item/location at representative scale.                      |
| NFR-2.2 | Meet FEFO selection latency target                       | M2        | `domain:lots`                                     | FEFO allocation achieves p95 < 100 ms for up to 500 active lots per item/location without weakening locks.                         |
| NFR-2.3 | Complete scheduled scans within half their interval      | M2        | `domain:platform`                                 | Hourly/daily tenant scans finish with at least 50% window headroom and expose duration/failure metrics.                            |
| NFR-3.1 | Design the ledger path for 99.9% availability            | M2        | `domain:ledger`, `domain:platform`                | Define SLO/SLIs, health behavior, failure budget, graceful dependency handling, and deployment verification.                       |
| NFR-3.2 | Provide at-least-once outbox delivery without event loss | M2        | `domain:platform`, `invariant`                    | Relay retries broker outages, records attempts, supports deduplication, and never marks unpublished events as published.           |
| NFR-3.3 | Prove network retries cannot duplicate transactions      | M2        | `domain:platform`, `domain:ledger`, `invariant`   | Retry/chaos tests verify one state change and a deterministic replay response.                                                     |
| NFR-4.1 | Prove cross-tenant data isolation                        | M1        | `domain:identity`, `invariant`                    | Composite ownership/RLS and repository integration tests block cross-tenant reads and references.                                  |
| NFR-4.2 | Preserve immutable VFD consumption evidence              | M1        | `domain:compliance`, `domain:ledger`, `invariant` | Every controlled consumption retains tenant, actor, VFD version, transaction time, product, group, quantity, and correction chain. |
| NFR-4.3 | Enforce location-scoped authorization                    | M2        | `domain:identity`, `domain:location`              | Cross-farm/site access is denied with 403 and covered by leakage tests.                                                            |
| NFR-4.4 | Load secrets from managed runtime configuration          | M2        | `domain:platform`                                 | No secrets in source or logs; validated environment/secret-provider configuration fails closed and supports rotation.              |
| NFR-5.1 | Keep domain code independent of frameworks               | M2        | `domain:platform`, `invariant`                    | Architecture tests fail on FastAPI, Pydantic, SQLAlchemy, Redis, or broker imports from the domain package.                        |
| NFR-5.2 | Achieve 90% branch coverage for critical domain rules    | M2        | `domain:platform`                                 | FEFO, dose, transfer, count, and approval domain packages meet ≥90% branch coverage without DB dependencies.                       |
| NFR-5.3 | Test repositories against real PostgreSQL                | M2        | `domain:platform`                                 | Testcontainers suite covers persistence, constraints, transactions, locks, RLS, and migrations; SQLite/mocks are not substitutes.  |
| NFR-5.4 | Detect breaking API contract changes                     | M2        | `domain:platform`                                 | Versioned OpenAPI snapshot/schema diff blocks unapproved breaking response/request changes.                                        |
| NFR-6.1 | Keep FastAPI workers horizontally scalable               | M2        | `domain:platform`                                 | Workers hold no session state; PostgreSQL/optional Redis stores shared state; multi-replica tests preserve behavior.               |
| NFR-6.2 | Decouple read-model scaling from ledger writes           | M2        | `domain:reporting`, `domain:platform`             | Outbox-driven projectors can rebuild and lag without blocking writes; freshness and lag are observable.                            |
| NFR-7.1 | Propagate correlation through commands and events        | M2        | `domain:platform`                                 | Correlation and idempotency identifiers appear in structured logs, DB/outbox metadata, and emitted events end-to-end.              |
| NFR-7.2 | Alert on critical invariant violations                   | M2        | `domain:platform`, `invariant`                    | Dose warnings, stale approvals, failed outbox deliveries, and lock/consistency failures produce structured metrics and alerts.     |

## Required Decision Issues

These issues were absorbed by [#87](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/87). **v1 rulings are recorded** in [context.md](context.md#business-policy-rulings-dec-1dec-7--87).

| Issue title                                            | Milestone | Labels                                                 | Ruling (summary)                                                                            |
| ------------------------------------------------------ | --------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------------- |
| Decide overlapping-VFD attribution                     | M1        | `type:decision`, `domain:compliance`, `invariant`      | DEC-1: explicit `vfd_id`; no auto-pick.                                                     |
| Decide dose scope when animal-group membership changes | M1        | `type:decision`, `domain:compliance`                   | DEC-2: stable `vfd.animal_group_id`; animal-level out of v1.                                |
| Decide the exact dose-limit boundary                   | M2        | `type:decision`, `domain:compliance`                   | DEC-3: exact `dose_limit` legal (`>` rejects).                                              |
| Decide purchase-order over-receipt behavior            | M2        | `type:decision`, `domain:procurement`                  | DEC-4: allow as explicit `OVER_RECEIVED` exception; never clamp; do not hard-block.         |
| Decide unsolicited receipt policy                      | M2        | `type:decision`, `domain:procurement`, `domain:ledger` | DEC-5: off-PO receipts disallowed; receipt requires PO receipt link; no direct receipt API. |
| Confirm single-product-per-bin operation               | M1        | `type:decision`, `domain:location`, `domain:ledger`    | DEC-6: multi-product bins allowed; FR-4.4 `bin_contents` is multi-item.                     |
| Choose VFD amendment and revocation semantics          | M1        | `type:decision`, `domain:compliance`, `invariant`      | DEC-7: immutable versions + `revoked_at`; do not rewrite validity/dose in place.            |

## Project Creation Checklist

- Create or reuse the two repository milestones above.
- Create only missing labels.
- Search issue titles and requirement IDs before creation to make the operation resumable.
- Put the requirement ID at the start of every issue body.
- Add every created issue to `https://github.com/users/Elmorralito/projects/3`.
- Verify every item appears in Project 3 and is available to view 1.
- If view 1 filters on a custom field, populate that field after inspecting `gh project field-list`.
- Link decision issues from blocked requirement issues.

## Created GitHub issues

Created on `Elmorralito/Piggies-VetPharma-Track`. Milestones: [M1](https://github.com/Elmorralito/Piggies-VetPharma-Track/milestone/1), [M2](https://github.com/Elmorralito/Piggies-VetPharma-Track/milestone/2). Board: [Project 3, view 1](https://github.com/users/Elmorralito/projects/3/views/1).

| #                                                                      | ID      | Title                                                       | Milestone                        |
| ---------------------------------------------------------------------- | ------- | ----------------------------------------------------------- | -------------------------------- |
| [1](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/1)   | FR-1.1  | Enforce tenant ownership across the data model              | M1 — Data model                  |
| [2](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/2)   | FR-1.2  | Implement owned JWT authentication                          | M2 — Application / backend layer |
| [3](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/3)   | FR-1.3  | Model the site-to-bin location hierarchy                    | M1 — Data model                  |
| [4](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/4)   | FR-1.4  | Enforce farm- and site-scoped roles                         | M2 — Application / backend layer |
| [5](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/5)   | FR-2.1  | Model inventory items and subtype extensions                | M1 — Data model                  |
| [6](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/6)   | FR-2.2  | Capture regulated medical-product attributes                | M1 — Data model                  |
| [7](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/7)   | FR-2.3  | Model directional per-item UoM conversions                  | M1 — Data model                  |
| [8](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/8)   | FR-2.4  | Soft-deactivate inventory items                             | M1 — Data model                  |
| [9](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/9)   | FR-2.5  | Model feed rations and versioned ingredient lines           | M1 — Data model                  |
| [10](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/10) | FR-2.6  | Trace mill batches into barn inventory                      | M1 — Data model                  |
| [11](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/11) | FR-3.1  | Model supplier purchase orders and lines                    | M1 — Data model                  |
| [12](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/12) | FR-3.2  | Receive purchase-order lines into traceable lots            | M2 — Application / backend layer |
| [13](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/13) | FR-3.3  | Support partial and repeated PO-line receipts               | M1 — Data model                  |
| [14](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/14) | FR-4.1  | Derive stock exclusively from the ledger                    | M1 — Data model                  |
| [15](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/15) | FR-4.2  | Allocate consumption by deterministic FEFO                  | M2 — Application / backend layer |
| [16](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/16) | FR-4.3  | Enforce an append-only signed inventory ledger              | M1 — Data model                  |
| [17](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/17) | FR-4.4  | Expose derived stock and bin-content queries                | M2 — Application / backend layer |
| [18](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/18) | FR-4.5  | Detect lots nearing expiry                                  | M2 — Application / backend layer |
| [19](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/19) | FR-5.1  | Enforce exactly two ledger legs per completed transfer      | M1 — Data model                  |
| [20](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/20) | FR-5.2  | Complete stock transfers atomically                         | M2 — Application / backend layer |
| [21](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/21) | FR-5.3  | Restrict transfer cancellation by state                     | M2 — Application / backend layer |
| [22](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/22) | FR-6.1  | Model physical counts and derived variances                 | M1 — Data model                  |
| [23](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/23) | FR-6.2  | Reject zero-variance adjustments                            | M2 — Application / backend layer |
| [24](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/24) | FR-6.3  | Make closed inventory counts immutable                      | M2 — Application / backend layer |
| [25](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/25) | FR-6.4  | Audit inventory adjustments                                 | M1 — Data model                  |
| [26](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/26) | FR-7.1  | Derive reorder points from stock-policy inputs              | M1 — Data model                  |
| [27](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/27) | FR-7.2  | Protect replenishment approvals with versions               | M2 — Application / backend layer |
| [28](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/28) | FR-7.3  | Require approval before replenishment dispatch              | M2 — Application / backend layer |
| [29](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/29) | FR-7.4  | Generate draft requests on reorder breach                   | M2 — Application / backend layer |
| [30](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/30) | FR-8.1  | Hard-block VFD-controlled consumption without authorization | M2 — Application / backend layer |
| [31](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/31) | FR-8.2  | Enforce VFD dose limits before commit                       | M2 — Application / backend layer |
| [32](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/32) | FR-8.3  | Derive withdrawal clearance from treatment facts            | M2 — Application / backend layer |
| [33](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/33) | FR-8.4  | Publish VFD expiry and dose-warning events                  | M2 — Application / backend layer |
| [34](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/34) | FR-9.1  | Make state-changing requests idempotent                     | M2 — Application / backend layer |
| [35](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/35) | FR-9.2  | Publish state changes through a transactional outbox        | M1 — Data model                  |
| [36](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/36) | FR-9.3  | Use cursor pagination for collection endpoints              | M2 — Application / backend layer |
| [37](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/37) | NFR-1.1 | Structurally prevent stock-balance drift                    | M1 — Data model                  |
| [38](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/38) | NFR-1.2 | Guarantee transfer-leg ACID consistency                     | M2 — Application / backend layer |
| [39](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/39) | NFR-1.3 | Prevent lost replenishment approvals                        | M2 — Application / backend layer |
| [40](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/40) | NFR-2.1 | Meet stock-on-hand query latency target                     | M1 — Data model                  |
| [41](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/41) | NFR-2.2 | Meet FEFO selection latency target                          | M2 — Application / backend layer |
| [42](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/42) | NFR-2.3 | Complete scheduled scans within half their interval         | M2 — Application / backend layer |
| [43](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/43) | NFR-3.1 | Design the ledger path for 99.9% availability               | M2 — Application / backend layer |
| [44](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/44) | NFR-3.2 | Provide at-least-once outbox delivery without event loss    | M2 — Application / backend layer |
| [45](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/45) | NFR-3.3 | Prove network retries cannot duplicate transactions         | M2 — Application / backend layer |
| [46](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/46) | NFR-4.1 | Prove cross-tenant data isolation                           | M1 — Data model                  |
| [47](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/47) | NFR-4.2 | Preserve immutable VFD consumption evidence                 | M1 — Data model                  |
| [48](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/48) | NFR-4.3 | Enforce location-scoped authorization                       | M2 — Application / backend layer |
| [49](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/49) | NFR-4.4 | Load secrets from managed runtime configuration             | M2 — Application / backend layer |
| [50](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/50) | NFR-5.1 | Keep domain code independent of frameworks                  | M2 — Application / backend layer |
| [51](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/51) | NFR-5.2 | Achieve 90% branch coverage for critical domain rules       | M2 — Application / backend layer |
| [52](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/52) | NFR-5.3 | Test repositories against real PostgreSQL                   | M2 — Application / backend layer |
| [53](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/53) | NFR-5.4 | Detect breaking API contract changes                        | M2 — Application / backend layer |
| [54](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/54) | NFR-6.1 | Keep FastAPI workers horizontally scalable                  | M2 — Application / backend layer |
| [55](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/55) | NFR-6.2 | Decouple read-model scaling from ledger writes              | M2 — Application / backend layer |
| [56](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/56) | NFR-7.1 | Propagate correlation through commands and events           | M2 — Application / backend layer |
| [57](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/57) | NFR-7.2 | Alert on critical invariant violations                      | M2 — Application / backend layer |
| [58](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/58) | DEC-1   | Decide overlapping-VFD attribution                          | M1 — Data model                  |
| [59](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/59) | DEC-2   | Decide dose scope when animal-group membership changes      | M1 — Data model                  |
| [60](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/60) | DEC-3   | Decide the exact dose-limit boundary                        | M2 — Application / backend layer |
| [61](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/61) | DEC-4   | Decide purchase-order over-receipt behavior                 | M2 — Application / backend layer |
| [62](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/62) | DEC-5   | Decide unsolicited receipt policy                           | M2 — Application / backend layer |
| [63](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/63) | DEC-6   | Confirm single-product-per-bin operation                    | M1 — Data model                  |
| [64](https://github.com/Elmorralito/Piggies-VetPharma-Track/issues/64) | DEC-7   | Choose VFD amendment and revocation semantics               | M1 — Data model                  |
