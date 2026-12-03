"""Turn a reviewed receipt into one draft purchase order. Does not receive stock."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import (
    ProcurementRepository,
    PurchaseOrderLineInput,
)
from piggies_vetpharma_track.application.ports.purchase_order_attachment import PurchaseOrderAttachmentRepository
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    DocumentStore,
    ReceiptImportRepository,
    StoredDocument,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_procurement import (
    CreatePurchaseOrderCommand,
    CreatePurchaseOrderHandler,
    CreatePurchaseOrderLineCommand,
)
from piggies_vetpharma_track.application.use_cases.manage_purchase_order_attachments import (
    UploadPurchaseOrderAttachmentCommand,
    UploadPurchaseOrderAttachmentHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT
from piggies_vetpharma_track.domain.feed_mill import MASS_TO_KG, VOLUME_TO_L
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import PROCUREMENT_ORDERS
from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    BLOCKING_CODES,
    INVOICE_NUMBER_MISSING,
)
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptOrderUploaderError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    MerchandiseLine,
    SupplierItemCandidate,
    match_supplier_item,
    parse_invoice_date,
    parse_merchandise,
)
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    read_printed_totals,
    reconcile_receipt_totals,
)

_REASON_UNMATCHED = "unmatched"
_REASON_NO_PRICE = "no_price"
_REASON_INCLUDED = "included"


@dataclass(frozen=True, slots=True)
class DraftReceiptLine:  # pylint: disable=too-many-instance-attributes
    """One parsed row and whether it became a purchase-order line."""

    description: str
    quantity: Decimal
    unit_cost: Decimal | None
    matched_item_id: UUID | None
    included: bool
    reason: str
    qty_uom: str | None = None
    suggested_item_class: str | None = None
    suggested_sack_weight: Decimal | None = None


@dataclass(frozen=True, slots=True)
class DraftReceiptPurchaseOrderResult:
    """Draft order for a receipt, or a parse report when no order was opened."""

    purchase_order_id: UUID | None
    po_number: str | None
    created: bool
    lines: tuple[DraftReceiptLine, ...]
    invoice_date: date | None = None


class DraftReceiptPurchaseOrderHandler:  # pylint: disable=too-many-instance-attributes
    """Create a draft order numbered with the PDF SHA-256. Approval stays a later confirm."""

    def __init__(
        self,
        *,
        imports: ReceiptImportRepository,
        orders: ProcurementRepository,
        creator: CreatePurchaseOrderHandler,
        authorizer: AuthorizeSiteScopedActionHandler,
        documents: DocumentStore,
        attachments: PurchaseOrderAttachmentRepository,
        uploader: UploadPurchaseOrderAttachmentHandler,
        settings: TenantSettingsRepository | None = None,
    ) -> None:
        self._imports = imports
        self._orders = orders
        self._creator = creator
        self._authorizer = authorizer
        self._documents = documents
        self._attachments = attachments
        self._uploader = uploader
        self._settings = settings

    def handle(  # pylint: disable=too-many-locals
        self,
        *,
        context: AuthContext,
        receipt_import_id: UUID,
        commit: bool = True,
        invoice_date: date | None = None,
        supplier_invoice_ref: str | None = None,
    ) -> DraftReceiptPurchaseOrderResult:
        """Parse the latest extraction and, when ``commit`` is set, open one draft order.

        A preview (``commit`` false) returns the line report and any order already
        opened for this PDF. It does not create or change an order. Opening an
        order is limited to the user who stored the receipt, and the order stays
        unconfirmed. Optional ``invoice_date`` / ``supplier_invoice_ref`` override
        PDF-parsed values (invoice ref is free text — no pattern check).
        """
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            PROCUREMENT_ORDERS,
        )
        if commit and context.user_id != snapshot.created_by_user_id:
            raise ReceiptOrderUploaderError()
        parsed = _parsed_lines(
            snapshot.extraction.lines if snapshot.extraction is not None else (),
            tax_rates=_tax_rates(self._settings, context.tenant_id),
            line_names=snapshot.line_names,
        )
        parsed_invoice_date = parse_invoice_date(
            tuple(line.raw_text for line in snapshot.extraction.lines) if snapshot.extraction is not None else ()
        )
        manual_invoice = (supplier_invoice_ref or "").strip() or None
        if commit and manual_invoice:
            snapshot = self._imports.set_manual_invoice_number(
                tenant_id=context.tenant_id,
                receipt_import_id=receipt_import_id,
                invoice_number=manual_invoice,
            )
        if snapshot.document is None or snapshot.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            return DraftReceiptPurchaseOrderResult(
                None,
                None,
                False,
                _report(parsed, {}),
                invoice_date=invoice_date or parsed_invoice_date,
            )
        po_number = snapshot.document.sha256
        existing = self._orders.find_purchase_order_by_number(
            tenant_id=context.tenant_id,
            po_number=po_number,
        )
        # Document-level assembly blocks still gate opening/confirming a PO, but
        # line reasons stay catalog-accurate so operators can register unmatched items.
        blocked = _submission_blocked(snapshot.extraction, manual_invoice=manual_invoice) or _totals_unreconciled(
            snapshot.extraction, parsed
        )
        candidates = tuple(
            SupplierItemCandidate(
                item_id=cand.item_id,
                name=cand.name,
                base_uom=cand.base_uom,
                item_class=cand.item_class,
                sack_weight=cand.sack_weight,
                bulk_density=cand.bulk_density,
                reference_product_id=cand.reference_product_id,
            )
            for cand in self._imports.list_supplier_catalog_candidates(
                tenant_id=context.tenant_id,
                supplier_id=snapshot.supplier_id,
            )
        )
        matched = _match(parsed, candidates)
        report = _report(parsed, matched)
        effective_date = invoice_date if invoice_date is not None else parsed_invoice_date
        invoice_ref = manual_invoice
        if invoice_ref is None and snapshot.extraction is not None and snapshot.extraction.invoice_numbers:
            invoice_ref = snapshot.extraction.invoice_numbers[0]
        if existing is not None:
            if not commit:
                return DraftReceiptPurchaseOrderResult(
                    existing.id,
                    existing.po_number,
                    False,
                    report,
                    invoice_date=existing.invoice_date or parsed_invoice_date,
                )
            if not blocked:
                self._orders.append_draft_lines(
                    tenant_id=context.tenant_id,
                    purchase_order_id=existing.id,
                    lines=tuple(
                        PurchaseOrderLineInput(
                            item_id=line.item_id,
                            line_number=line.line_number,
                            qty_ordered=line.qty_ordered,
                            qty_uom=line.qty_uom,
                            unit_cost=line.unit_cost,
                            currency=line.currency,
                        )
                        for line in _order_lines(parsed, matched)
                    ),
                )
            self._attach_source_pdf(context=context, purchase_order_id=existing.id, document=snapshot.document)
            self._imports.note_order_opened(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            update_fields: set[str] = set()
            if invoice_date is not None:
                update_fields.add("invoice_date")
            if manual_invoice is not None:
                update_fields.add("supplier_invoice_ref")
            if update_fields:
                self._orders.update_draft_purchase_order(
                    tenant_id=context.tenant_id,
                    purchase_order_id=existing.id,
                    supplier_invoice_ref=manual_invoice,
                    invoice_date=invoice_date,
                    fields=frozenset(update_fields),
                )
            elif parsed_invoice_date is not None:
                self._orders.record_invoice_date(
                    tenant_id=context.tenant_id,
                    purchase_order_id=existing.id,
                    invoice_date=parsed_invoice_date,
                )
            refreshed = self._orders.find_purchase_order_by_number(
                tenant_id=context.tenant_id,
                po_number=po_number,
            )
            return DraftReceiptPurchaseOrderResult(
                existing.id,
                existing.po_number,
                False,
                report,
                invoice_date=(
                    refreshed.invoice_date
                    if refreshed is not None and refreshed.invoice_date is not None
                    else effective_date
                ),
            )
        order_lines = _order_lines(parsed, matched)
        if not commit or blocked or not order_lines:
            return DraftReceiptPurchaseOrderResult(
                None,
                po_number,
                False,
                report,
                invoice_date=effective_date,
            )
        created = self._creator.handle(
            context=context,
            command=CreatePurchaseOrderCommand(
                supplier_id=snapshot.supplier_id,
                destination_site_id=snapshot.destination_site_id,
                po_number=po_number,
                lines=order_lines,
                supplier_invoice_ref=invoice_ref,
                invoice_date=effective_date,
            ),
        )
        self._attach_source_pdf(context=context, purchase_order_id=created.id, document=snapshot.document)
        self._imports.note_order_opened(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        return DraftReceiptPurchaseOrderResult(
            created.id,
            created.po_number,
            True,
            report,
            invoice_date=effective_date,
        )

    def _attach_source_pdf(
        self,
        *,
        context: AuthContext,
        purchase_order_id: UUID,
        document: StoredDocument,
    ) -> None:
        """Copy the intake PDF onto the order once. A second open does not add another file."""
        already = self._attachments.list_for_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=purchase_order_id,
        )
        if any(item.sha256 == document.sha256 for item in already):
            return
        content = self._documents.open(tenant_id=context.tenant_id, storage_key=document.storage_key)
        filename = document.original_filename.strip() or "comprobante.pdf"
        self._uploader.handle(
            context=context,
            command=UploadPurchaseOrderAttachmentCommand(
                purchase_order_id=purchase_order_id,
                filename=filename,
                content=content,
            ),
        )


def _submission_blocked(extraction: object | None, *, manual_invoice: str | None) -> bool:
    """True when assembly still blocks PO open after an optional operator invoice override."""
    if extraction is None or not bool(getattr(extraction, "submission_blocked", False)):
        return False
    codes = tuple(str(code) for code in (getattr(extraction, "blocking_codes", ()) or ()))
    remaining = [code for code in codes if code != INVOICE_NUMBER_MISSING and code in BLOCKING_CODES]
    if remaining:
        return True
    if INVOICE_NUMBER_MISSING in codes:
        return not bool(manual_invoice)
    return True


def _totals_unreconciled(extraction: object | None, parsed: tuple[MerchandiseLine, ...]) -> bool:
    """True when the printed footer is not explained by the parsed merchandise lines.

    The stored assembly gates cannot see the lines, so the check runs here at PO-open time.
    """
    if extraction is None:
        return False
    rows = getattr(extraction, "lines", ()) or ()
    printed = read_printed_totals(str(getattr(row, "raw_text", "")) for row in rows)
    return bool(reconcile_receipt_totals(parsed, printed))


def _tax_rates(settings: TenantSettingsRepository | None, tenant_id: UUID) -> tuple[Decimal, ...]:
    if settings is None:
        return ()
    current = settings.get(tenant_id=tenant_id)
    return tuple(
        rate
        for rate in (
            current.receipt_iva_rate_percent,
            current.receipt_retention_rate_percent,
            current.receipt_other_deduction_rate_percent,
        )
        if rate > 0
    )


def _parsed_lines(
    lines: tuple[object, ...],
    *,
    tax_rates: tuple[Decimal, ...] = (),
    line_names: Mapping[str, str] | None = None,
) -> tuple[MerchandiseLine, ...]:
    rows: list[tuple[int, int, str]] = []
    for line in lines:
        page_number = getattr(line, "page_number", None)
        line_index = getattr(line, "line_index", None)
        raw_text = getattr(line, "raw_text", None)
        if isinstance(page_number, int) and isinstance(line_index, int) and isinstance(raw_text, str):
            rows.append((page_number, line_index, raw_text))
    parsed = parse_merchandise(tuple(rows), tax_rates=tax_rates)
    names = line_names or {}
    return tuple(
        replace(line, description=names.get(line_key(line), line.description).strip().upper()) for line in parsed
    )


def line_key(line: MerchandiseLine) -> str:
    """Stable id of a parsed row inside one document."""
    return f"{line.page_number}:{line.line_index}"


def _match(
    parsed: tuple[MerchandiseLine, ...],
    candidates: tuple[SupplierItemCandidate, ...],
) -> dict[int, SupplierItemCandidate]:
    found: dict[int, SupplierItemCandidate] = {}
    for index, line in enumerate(parsed):
        item = match_supplier_item(line.description, candidates)
        if item is not None:
            found[index] = item
    return found


def _resolve_order_qty_uom(line: MerchandiseLine, item: SupplierItemCandidate) -> str:
    """Use ``sack`` or parsed mass/volume UoM for feed items when convertible, else ``item.base_uom``."""
    if item.item_class != ITEM_CLASS_FEED_INGREDIENT or line.uom is None:
        return item.base_uom
    if line.uom == "sack" and item.sack_weight is not None and item.sack_weight > 0:
        return "sack"
    if line.uom in MASS_TO_KG and item.base_uom in MASS_TO_KG:
        return line.uom
    if line.uom in VOLUME_TO_L and item.bulk_density is not None and item.bulk_density > 0:
        return line.uom
    return item.base_uom


def _report(
    parsed: tuple[MerchandiseLine, ...],
    matched: dict[int, SupplierItemCandidate],
) -> tuple[DraftReceiptLine, ...]:
    """Catalog match status per parsed row.

    Extraction ``submission_blocked`` is enforced at PO open time, not here — so
    unmatched merchandise stays actionable for catalog registration.
    """
    rows: list[DraftReceiptLine] = []
    for index, line in enumerate(parsed):
        item = matched.get(index)
        if item is None:
            reason = _REASON_UNMATCHED
            included = False
            qty_uom = line.uom
            suggested_class = "feed_ingredient" if line.feed_signal else None
            suggested_sack_wt = line.sack_weight
        elif line.unit_cost is None:
            reason = _REASON_NO_PRICE
            included = False
            qty_uom = _resolve_order_qty_uom(line, item)
            suggested_class = item.item_class
            suggested_sack_wt = item.sack_weight if item.sack_weight is not None else line.sack_weight
        else:
            reason = _REASON_INCLUDED
            included = True
            qty_uom = _resolve_order_qty_uom(line, item)
            suggested_class = item.item_class
            suggested_sack_wt = item.sack_weight if item.sack_weight is not None else line.sack_weight
        rows.append(
            DraftReceiptLine(
                description=line.description,
                quantity=line.quantity,
                unit_cost=line.unit_cost,
                matched_item_id=None if item is None else item.item_id,
                included=included,
                reason=reason,
                qty_uom=qty_uom,
                suggested_item_class=suggested_class,
                suggested_sack_weight=suggested_sack_wt,
            )
        )
    return tuple(rows)


def _order_lines(
    parsed: tuple[MerchandiseLine, ...],
    matched: dict[int, SupplierItemCandidate],
) -> tuple[CreatePurchaseOrderLineCommand, ...]:
    commands: list[CreatePurchaseOrderLineCommand] = []
    number = 1
    for index, line in enumerate(parsed):
        item = matched.get(index)
        if item is None or line.unit_cost is None:
            continue
        commands.append(
            CreatePurchaseOrderLineCommand(
                item_id=item.item_id,
                line_number=number,
                qty_ordered=line.quantity,
                qty_uom=_resolve_order_qty_uom(line, item),
                unit_cost=line.unit_cost,
                currency="COP",
            )
        )
        number += 1
    return tuple(commands)
