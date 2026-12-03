# Receipt Intelligence — Delivery Strategy

## Outcome

Turn a supplier PDF into inventory facts without letting the parser write stock. Receipt Intelligence is a Procurement subdomain inside the existing FastAPI service. It keeps the original document, extracts and reviews it, and only then calls the purchase-order and receiving handlers that already exist.

Live symbols this plan must keep calling:

- `CreatePurchaseOrderHandler` in `application/use_cases/manage_procurement.py`
- `ReceivePurchaseOrderLineHandler` in `application/use_cases/receive_purchase_order_line.py`
- `AuthorizeSiteScopedActionHandler.assert_ledger_write` for the `inventory_manager` who loads, reviews, and approves the import (DEC-RI-6)
- `IdempotencyGate` plus flush-only `SqlAlchemyUnitOfWork` on mutating routes
- Postgres RLS via `set_tenant_rls_context` (`app.tenant_id`, role `piggies_app`)

A supplier invoice is an external document. It is not a purchase order and it is not a receipt. Off-PO receiving stays forbidden (DEC-5).

## Where v1 storage differs from the architecture note

The architecture allows object storage or a local volume behind `DocumentStore`. `storage_key` is server-generated (`ri/{tenant_id}/{bundle_id}`) and is not client input.

- **Default / tests:** `DOCUMENT_STORE_BACKEND=sql` keeps PDF bytes in `receipt_document_bundle.content`.
- **Lab / public (DEC with papita-terraform-proxmox-lab#94):** `DOCUMENT_STORE_BACKEND=s3` writes zero new `bytea` payloads; Postgres keeps metadata + `sha256` only. Objects are **encrypted at rest** with SSE-S3 (`AES256` on every PutObject; bucket IAM denies unencrypted puts) and **gzip-compressed** in lab via `DOCUMENT_S3_COMPRESS=true` (metadata `piggies-compressed=gzip`; SHA-256 remains over raw PDF bytes). Dual-read serves legacy `content` (SHA-256 verified) until `python -m piggies_vetpharma_track.infrastructure.persistence.migrate_receipt_blobs` copies rows and nulls them.
- **Cutover order:** (1) Alembic `0092` → (2) set `DOCUMENT_STORE_BACKEND=s3` + `DOCUMENT_S3_*` + `DOCUMENT_S3_COMPRESS=true` on backend and receipt-extract → (3) deploy → (4) run `migrate_receipt_blobs` from a pod/context with S3 HTTPS egress (not the Alembic-only Helm migrate Job when NetworkPolicy is on) → (5) verify open/extract.
- **NetworkPolicy:** lab uses public AWS S3 on `:443`. `DOCUMENT_S3_ENDPOINT_URL` for LAN MinIO/TrueNAS needs an extra egress allow (private CIDRs are denied today); do not flip to LAN without that policy.
- **PO attachments (#185):** same `DOCUMENT_STORE_BACKEND=s3` flag; keys `po/{tenant_id}/{attachment_id}`; Alembic `0093`; migrate with `python -m piggies_vetpharma_track.infrastructure.persistence.migrate_po_attachment_blobs`. Lab IAM must allow prefix `po/` (with `ri/`).

Increment 1 left the import in `uploaded`. Increment 2 queues extraction when the PDF is attached. The import moves to `extracting`. A worker reads embedded text, asks an OCR port when that text is thin, stores page artifacts, and stops in `needs_review`. It does not post stock. Ambiguous page or invoice boundaries set `submission_blocked` and do not create a child import.

## State machine

| State                | Next states                                       | Authoritative catalog / PO / lot / ledger effect                                   |
| -------------------- | ------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `uploaded`           | `extracting`, `cancelled`                         | None                                                                               |
| `extracting`         | `needs_review`, `failed`                          | None                                                                               |
| `needs_review`       | `pending_approval`, `extracting`, `cancelled`     | None                                                                               |
| `pending_approval`   | `approved_for_apply`, `needs_review`, `cancelled` | None                                                                               |
| `approved_for_apply` | `finalized`, `needs_review`, `cancelled`          | None. Approval releases the snapshot.                                              |
| `finalized`          | none                                              | Catalog drafts and aliases become active. PO, lots, receipt facts, ledger, outbox. |
| `failed`             | `extracting`, `cancelled`                         | None                                                                               |
| `cancelled`          | none                                              | None                                                                               |

`inventory_manager` at the destination site loads the PDF, reviews it, and later finalizes. DEC-RI-6: auto-finalization stays off. The same user who loaded the receipt and is reviewing it must record an explicit approval before finalization. That choice overrides the architecture note's distinct-approver rule so one person can finish the import. `purchase_order.approved_by_user_id` and `approved_at` copy that user, not the OCR worker. Those columns are a later migration. Existing purchase orders stay null. Do not backfill from a guessed actor.

## Increments

| Increment                          | Deliverable                                                                                    | Exit criterion                                                                                                                   | Calls                                                           |
| ---------------------------------- | ---------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| 1. Foundation                      | Import, bundle, extraction-run schema, RLS, state machine, PDF retain, intake form             | PDF stored tenant-safely. Zero rows in `purchase_order`, `inventory_lot`, `input_transaction`, `inventory_item`.                 | None of the receive path                                        |
| 2. Extraction and assembly         | Text-first extractor, OCR fallback, page artifacts, generic parser                             | Unrecognized documents reach `needs_review` with evidence. Ambiguous page or invoice boundaries block.                           | Document store only                                             |
| 3. Initial templates               | Template DSL, fixture runner, Bioaditivos and Ivanagro v1                                      | Four supplied PDFs parse to the approved field set                                                                               | Template compiler                                               |
| 4. Catalog and money               | Aliases, catalog drafts, total components, reconciliation, Excel staging                       | No active item or alias before full approval                                                                                     | Catalog draft tables only                                       |
| 5. Approval and finalization       | Snapshot hash, explicit approval by the loader/reviewer, PO approver columns, one Unit of Work | Upload and OCR do not post stock. Final PO stores that user's id and approval time. Injected failure leaves zero partial facts.  | `CreatePurchaseOrderHandler`, `ReceivePurchaseOrderLineHandler` |
| 6. Substitution and correction     | Equivalence rules, PO-line substitution, correction cases                                      | Ordered and actual products stay distinct. History is compensated, not edited.                                                   | Existing receive and ledger correction handlers                 |
| 7. Non-LLM learning and operations | Labels, model registry, shadow scoring, drift queue, admin retention control, runbook          | Suggestions can be turned off. Templates and human approval still run. Retention purge runs only after the tenant sets a period. | No generative model API                                         |

## Product decisions (confirmed)

OCR and templates do not invent these. Confirmed 2026-10-02.

| Id       | Ruling                                                                                                                                                                                                                                                                                                                                                                                                                 |
| -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| DEC-RI-1 | One default receiving bin is configured **per barn**. When that barn has no active default bin, the reviewer picks a bin before approval.                                                                                                                                                                                                                                                                              |
| DEC-RI-2 | `received_at` is finalization time. Invoice date stays a separate field.                                                                                                                                                                                                                                                                                                                                               |
| DEC-RI-3 | PO number is `IMP-{supplier_code}-{normalized_external_document_number}`. The supplier invoice number stays in its own field.                                                                                                                                                                                                                                                                                          |
| DEC-RI-4 | A noninventory line can be excluded only with a reason, and only when document totals still reconcile.                                                                                                                                                                                                                                                                                                                 |
| DEC-RI-5 | A new medical product raises a compliance alert for regulated attributes and veterinary sign-off. Description text never fills those attributes. The gate follows the admin-console toggle `compliance_module_enabled`. When that toggle is on, the alert blocks approval until the attributes and sign-off are present. When the toggle is off, the import does not alert and does not block on that veterinary gate. |
| DEC-RI-6 | Auto-finalization stays off. The user who loaded the receipt and is reviewing it must explicitly approve the snapshot before finalization.                                                                                                                                                                                                                                                                             |
| DEC-RI-7 | The admin console will offer a tenant document-retention period. No period is hardcoded. Until a tenant sets one, source PDFs are kept.                                                                                                                                                                                                                                                                                |
| DEC-RI-8 | COP reconciliation tolerance is 0 after integer normalization.                                                                                                                                                                                                                                                                                                                                                         |

## Controls that later increments must keep

- One uploaded PDF is a bundle. Invoice segmentation and multi-page assembly happen before review. A page break is not an invoice boundary and not a line close.
- Reconciliation: merchandise line totals, plus tax, freight, charges, minus discounts and retentions, must explain the payable total. Unexplained variance blocks approval.
  - Scope: the block applies to feed receipts (`feed_mill` intake, or rows that read as feed). Other receipts, such as veterinary products, are never blocked by it. The same findings come back as review notes.
  - The user always receives the result: the draft-order response carries `blocking_codes` and `review_codes`, and the intake screen shows them. A footer that cannot be read does not block. It asks the user to review.
  - A row with no price takes it from the footer only when it is the one row missing, or is booked at 0 when the footer is already explained without it. Both are flagged for review. Otherwise it stays unpriced. A new catalog item takes the same settled, ex-IVA price as the order line.
  - When the document prints no IVA, the tenant's configured IVA rate settles it (prices that include IVA are taken to ex-IVA, an unprinted tax is estimated), flagged for review. A printed IVA is never replaced.
  - A row counted in sacks weighs sacks × the weight of one sack (from the row, else the catalog). The sum is the total weight, checked against a printed `TOTAL PESO` when there is one.
  - Rows that show no unit are never assumed to be sacks. For feed receipts the user enters the delivery weight (delivery note or scale), a plain number up to 1,000,000 kg. When that weight divided by those rows' units is within 10% of 40 kg or 50 kg, the screen suggests sacks of that size. The rows count as sacks only after the user confirms. A weight per unit near neither size is reported and nothing is suggested.
- Matching order, when built: exact supplier-SKU alias, exact description/presentation alias, exact internal item code, approved normalized-name alias, human-accepted candidates, then a catalog draft. Normalization does not turn `50 ML` into `100 ML` or fold lot tokens into the item name.
  - Built so far: a row whose bracketed supplier code (`[031557]`) equals exactly one active item's supplier SKU for that supplier is bound to that item, whatever the name says. When no item has the code, or several do, the names decide (among the items sharing the code). Catalog provisioning stores the code on new items and fills it in on an existing item that has none.
- Medical and agro-supply suppliers (Ivanagro medicines, Tierragro / Pérez y Cardona, Nutrifarm) sell no feed. Their receipts are read in the general intake, and the footer check only asks the user to review them. Their layouts are read like this:
  - Ivanagro (SAP / FACTURE): `CODE qty desc% iva total unit NAME`. The printed unit is rounded to whole pesos, so the unit is the row total ÷ quantity (`53,884 ÷ 475 = 113.44`). The invoice number is printed without its prefix (`No: 1855804`), so it takes the prefix of the printed DIAN range (`DESDE FERI 1850001 HASTA 2000000`) and only when it falls inside it (`FERI1855804`). The footer comes from the `% BASE IVA TOTAL` table, and a row counts only when its rate explains its tax and base + tax is its total.
  - Tierragro (The Factory HKA): `# CODE qty 94 NAME unit IVA rate tax [discount] total`. The unit is ex-IVA, and the total carries the row's tax, so a row is read only when `qty × unit − discount` is the total or the total less the printed tax. The code column is the supplier code and binds the row like a bracketed one. The number is `Nro. Doc.` (`TMCF65310`) and the date is `Fecha y Hora de Generación`. The validity range of the numbering resolution (`Fecha: 2025-12-26 hasta 2026-12-26`) is never the issue date. The page text of this layout comes out bottom-up, so rows can arrive in reverse order.
  - Nutrifarm: `# NAME qty total unit tax`. The line total is printed before the unit, so the unit is the next amount only when `qty × next` is that total. Any other row keeps the first amount as its unit.
  - A total label that starts its line is stored as a total, not a line. `TOTAL BRUTO 18,840.00` is a merchandise total with its amount, and a total that names its own value (`TOTAL Anticipos: 0.00`, `Total items: 1`) no longer takes the amount printed on the line above it. The footer check reads only the lines, as before.
- Barn routing: a row that names a feed stage (`prebaiting`, `nursery`, `sow`) carries it to the receiving screen, which defaults the destination bin to a bin in a barn that runs that stage. Stage codes are matched by equality with the barn's effective stage code. When no barn runs the stage, the screen says so and the first bin stays the default. The user can always choose another bin.
- Templates are validated JSON. No user Python, shell, SQL, or unbounded regular expressions.
- Extraction and ranking stay non-LLM. If models are absent, templates plus review still work.
- Substitutions and corrections add facts. They do not edit finalized imports, `purchase_order_line.item_id`, lots, receipts, or ledger rows.
- Logs omit raw PDF bytes, full document text, and invoice identifiers.

## Verification

- Domain tests for the state machine and PDF limits.
- Architecture import test stays green (no FastAPI, Pydantic, or SQLAlchemy in `domain/`).
- Mutating routes use `IdempotencyGate`.
- PostgreSQL test: checksum unique, other tenant gets 404, upload creates no purchase order, lot, or ledger row.
- Later: the loader/reviewer must explicitly approve (DEC-RI-6), an edit after that approval returns the import to review, and fault injection rolls back the whole finalization. With `compliance_module_enabled` on, a medical draft missing regulated attributes cannot be approved. With it off, that veterinary gate is silent.

## Risks

- Duplicate business receipt if fingerprint checks slip past the checksum.
- Partial commit if finalization opens a second transaction.
- Cross-tenant PDF read if a storage URL is returned instead of an authorized download.
- Template DSL becoming executable code.
- Medical attributes inferred from words such as “iny” or “vaccine”.
