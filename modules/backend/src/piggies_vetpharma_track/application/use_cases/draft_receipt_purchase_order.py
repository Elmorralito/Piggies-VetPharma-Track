"""Turn a reviewed receipt into one draft purchase order. Does not receive stock."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import (
    ProcurementRepository,
    PurchaseOrderLineInput,
)
from piggies_vetpharma_track.application.ports.purchase_order_attachment import PurchaseOrderAttachmentRepository
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    DocumentStore,
    PendingProductProposalSnapshot,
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
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    ReceiptManualLineItemError,
    ReceiptOrderUploaderError,
)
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
    DEFAULT_TOTAL_FORMULA,
    ManualTotalsOverride,
    ReceiptCheck,
    ReceiptTotalFormula,
    ReconciliationSummary,
    SackSuggestion,
    check_receipt_totals,
    read_printed_totals,
)

_REASON_UNMATCHED = "unmatched"
_REASON_NO_PRICE = "no_price"
_REASON_INCLUDED = "included"
_REASON_STAGED_NEW_PRODUCT = "staged_new_product"
_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_COST_PLACES = Decimal("0.000001")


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
    # Weight of the row in kg (sacks × sack weight for a row counted in sacks). None when unknown.
    total_weight_kg: Decimal | None = None
    # How the price was settled when the row did not print it: ``from_totals``, ``zero``, ``iva_removed``.
    price_note: str | None = None
    # Feed stage the row's name points to (``prebaiting``, ``nursery``, ``sow``). Routes it to the barns running it.
    production_stage: str | None = None
    # Per-line discount and IVA percentages read from the receipt (0 when absent).
    discount_percent: Decimal = Decimal("0")
    iva_percent: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class LineCorrection:
    """Operator correction to one parsed line's quantity, unit cost, discount %, and/or IVA %."""

    line_index: int
    quantity: Decimal | None = None
    unit_cost: Decimal | None = None
    discount_percent: Decimal | None = None
    iva_percent: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ManualReceiptLine:
    """Operator-added line for a product omitted from PDF extraction or parsing."""

    quantity: Decimal
    unit_cost: Decimal
    item_id: UUID | None = None
    description: str = ""
    discount_percent: Decimal = Decimal("0")
    iva_percent: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class DraftReceiptPurchaseOrderResult:  # pylint: disable=too-many-instance-attributes
    """Draft order for a receipt, or a parse report when no order was opened.

    ``blocking_codes`` are the totals checks that stopped the order from opening. ``review_codes`` are
    checks that did not stop it but that the user should look at. Both are empty when the footer agrees.
    """

    purchase_order_id: UUID | None
    po_number: str | None
    created: bool
    lines: tuple[DraftReceiptLine, ...]
    invoice_date: date | None = None
    blocking_codes: tuple[str, ...] = ()
    review_codes: tuple[str, ...] = ()
    total_weight_kg: Decimal | None = None
    estimated_iva: Decimal | None = None
    sack_suggestion: SackSuggestion | None = None
    reconciliation: ReconciliationSummary | None = None
    pending_products: tuple[PendingProductProposalSnapshot, ...] = ()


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

    def handle(  # pylint: disable=too-many-locals,too-many-arguments,too-many-statements
        self,
        *,
        context: AuthContext,
        receipt_import_id: UUID,
        commit: bool = True,
        invoice_date: date | None = None,
        supplier_invoice_ref: str | None = None,
        total_weight_kg: Decimal | None = None,
        confirmed_sack_kg: Decimal | None = None,
        manual_totals: ManualTotalsOverride | None = None,
        line_corrections: Sequence[LineCorrection] = (),
        manual_lines: Sequence[ManualReceiptLine] = (),
    ) -> DraftReceiptPurchaseOrderResult:
        """Parse the latest extraction and, when ``commit`` is set, open one draft order.

        A preview (``commit`` false) returns the line report and any order already
        opened for this PDF. It does not create or change an order. Opening an
        order is limited to the user who stored the receipt, and the order stays
        unconfirmed. Optional ``invoice_date`` / ``supplier_invoice_ref`` override
        PDF-parsed values (invoice ref is free text — no pattern check). ``total_weight_kg`` is the
        delivery weight the user entered. When it divided by the units of rows that show no unit is
        about one sack size, the result suggests sacks. Those rows count as sacks only once the user
        passes that size back as ``confirmed_sack_kg``.
        """
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            PROCUREMENT_ORDERS,
        )
        if commit and context.user_id != snapshot.created_by_user_id:
            raise ReceiptOrderUploaderError()
        parsed = _apply_line_corrections(
            _parsed_lines(
                snapshot.extraction.lines if snapshot.extraction is not None else (),
                tax_rates=_tax_rates(self._settings, context.tenant_id),
                line_names=snapshot.line_names,
            ),
            line_corrections,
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
        iva_rate = _tenant_iva_rate(self._settings, context.tenant_id)
        total_formula = self._orders.get_supplier_receipt_total_formula(
            tenant_id=context.tenant_id,
            supplier_id=snapshot.supplier_id,
        )
        if snapshot.document is None or snapshot.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            unopened = _run_checks(
                snapshot.extraction,
                parsed,
                {},
                intake_context=snapshot.intake_context,
                iva_rate=iva_rate,
                total_weight_kg=total_weight_kg,
                confirmed_sack_kg=confirmed_sack_kg,
                manual_totals=manual_totals,
                total_formula=total_formula,
            )
            return DraftReceiptPurchaseOrderResult(
                None,
                None,
                False,
                _report(unopened.lines, {}, unopened.check),
                invoice_date=invoice_date or parsed_invoice_date,
                **_check_fields(unopened),
            )
        po_number = snapshot.document.sha256
        existing = self._orders.find_purchase_order_by_number(
            tenant_id=context.tenant_id,
            po_number=po_number,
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
                supplier_sku=cand.supplier_sku,
            )
            for cand in self._imports.list_supplier_catalog_candidates(
                tenant_id=context.tenant_id,
                supplier_id=snapshot.supplier_id,
            )
        )
        parsed, manual_matched = _append_manual_lines(parsed, manual_lines, candidates)
        matched = {**_match(parsed, candidates), **manual_matched}
        checked = _run_checks(
            snapshot.extraction,
            parsed,
            matched,
            intake_context=snapshot.intake_context,
            iva_rate=iva_rate,
            total_weight_kg=total_weight_kg,
            confirmed_sack_kg=confirmed_sack_kg,
            manual_totals=manual_totals,
            has_line_corrections=bool(manual_lines)
            or any(
                corr.quantity is not None
                or corr.unit_cost is not None
                or corr.discount_percent is not None
                or corr.iva_percent is not None
                for corr in line_corrections
            ),
            total_formula=total_formula,
        )
        parsed = checked.lines
        # Document-level assembly blocks and totals mismatches still gate opening/confirming a PO, but
        # line reasons stay catalog-accurate so operators can register unmatched items.
        pending_products = self._imports.list_pending_products(
            tenant_id=context.tenant_id,
            receipt_import_id=receipt_import_id,
            status="pending",
        )
        pending_by_line = {item.line_index: item for item in pending_products}
        blocked = _submission_blocked(snapshot.extraction, manual_invoice=manual_invoice) or bool(checked.blocking)
        report = _report(parsed, matched, checked.check, pending_by_line=pending_by_line)
        check_fields = _check_fields(checked)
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
                    pending_products=pending_products,
                    **check_fields,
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
                pending_products=pending_products,
                **check_fields,
            )
        order_lines = _order_lines(parsed, matched)
        if not commit or blocked or (not order_lines and not pending_products):
            return DraftReceiptPurchaseOrderResult(
                None,
                po_number,
                False,
                report,
                invoice_date=effective_date,
                pending_products=pending_products,
                **check_fields,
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
            pending_products=pending_products,
            **check_fields,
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


@dataclass(frozen=True, slots=True)
class _Checked:
    """Rows after the totals check, plus which codes stop the order and which ask for review."""

    lines: tuple[MerchandiseLine, ...]
    check: ReceiptCheck
    blocking: tuple[str, ...]
    review: tuple[str, ...]


def _printed_totals(extraction: object | None) -> Any:
    """Read printed totals from both ``extraction.lines`` and ``extraction.totals``."""
    rows = (getattr(extraction, "lines", ()) or ()) if extraction is not None else ()
    extracted_totals = (getattr(extraction, "totals", ()) or ()) if extraction is not None else ()
    total_lines = (
        f"{getattr(total, 'label', '')} {getattr(total, 'amount_text', '')}".strip()
        for total in extracted_totals
        if getattr(total, "amount_text", "")
    )
    return read_printed_totals([*(str(getattr(row, "raw_text", "")) for row in rows), *total_lines])


def _run_checks(  # pylint: disable=too-many-arguments
    extraction: object | None,
    parsed: tuple[MerchandiseLine, ...],
    matched: Mapping[int, SupplierItemCandidate],
    *,
    intake_context: str,
    iva_rate: Decimal | None,
    total_weight_kg: Decimal | None = None,
    confirmed_sack_kg: Decimal | None = None,
    manual_totals: ManualTotalsOverride | None = None,
    has_line_corrections: bool = False,
    total_formula: ReceiptTotalFormula = DEFAULT_TOTAL_FORMULA,
) -> _Checked:
    """Check the parsed rows against the printed footer.

    The stored assembly gates cannot see the lines, so the check runs here. A mismatch stops the order
    only for feed receipts (``feed_mill`` intake, or rows that read as feed) when the operator has
    not yet supplied manual totals or line corrections. Once the user corrects the numbers, any
    remaining mismatch is surfaced as a review item so the draft PO can be loaded and reviewed.
    """
    if not parsed:
        return _Checked(parsed, ReceiptCheck(lines=parsed), (), ())
    printed = _printed_totals(extraction)
    enforced = is_feed_receipt(intake_context, parsed)
    check = check_receipt_totals(
        parsed,
        printed,
        iva_rate=iva_rate,
        catalog_sack_kg=_catalog_sack_kg(matched),
        # The delivery weight and the sack confirmation only mean something for feed.
        total_weight_kg=total_weight_kg if enforced else None,
        confirmed_sack_kg=confirmed_sack_kg if enforced else None,
        manual_totals=manual_totals,
        total_formula=total_formula,
    )
    operator_corrected = has_line_corrections or (manual_totals is not None and manual_totals.has_values())
    if enforced and not operator_corrected:
        return _Checked(check.lines, check, check.mismatches, check.review)
    return _Checked(check.lines, check, (), (*check.mismatches, *check.review))


def _gross_unit_cost(line: MerchandiseLine) -> Decimal | None:
    """Recover the pre-discount unit price from a parsed line whose ``unit_cost`` is net of ``discount_percent``."""
    if line.unit_cost is None:
        return None
    old_disc = line.discount_percent or _ZERO
    if _ZERO < old_disc < _HUNDRED:
        return line.unit_cost / (Decimal("1") - old_disc / _HUNDRED)
    return line.unit_cost


def _apply_line_corrections(
    parsed: tuple[MerchandiseLine, ...],
    corrections: Sequence[LineCorrection],
) -> tuple[MerchandiseLine, ...]:
    """Apply operator quantity, unit-cost, discount %, and IVA % corrections by 0-based line index."""
    if not corrections or not parsed:
        return parsed
    by_index: dict[int, LineCorrection] = {
        corr.line_index: corr for corr in corrections if 0 <= corr.line_index < len(parsed)
    }
    if not by_index:
        return parsed
    updated: list[MerchandiseLine] = []
    for idx, line in enumerate(parsed):
        corr = by_index.get(idx)
        if corr is None:
            updated.append(line)
            continue
        next_qty = corr.quantity if corr.quantity is not None and corr.quantity > 0 else line.quantity
        next_disc = (
            corr.discount_percent
            if corr.discount_percent is not None and _ZERO <= corr.discount_percent <= _HUNDRED
            else line.discount_percent
        )
        next_iva = (
            corr.iva_percent
            if corr.iva_percent is not None and _ZERO <= corr.iva_percent <= _HUNDRED
            else line.iva_percent
        )
        if corr.unit_cost is not None and corr.unit_cost >= 0:
            if next_disc is not None and next_disc > _ZERO:
                next_cost: Decimal | None = (corr.unit_cost * (Decimal("1") - next_disc / _HUNDRED)).quantize(
                    _COST_PLACES,
                    rounding=ROUND_HALF_UP,
                )
            else:
                next_cost = corr.unit_cost
        elif corr.discount_percent is not None and _ZERO <= corr.discount_percent <= _HUNDRED:
            gross = _gross_unit_cost(line)
            next_cost = (
                (gross * (Decimal("1") - corr.discount_percent / _HUNDRED)).quantize(
                    _COST_PLACES,
                    rounding=ROUND_HALF_UP,
                )
                if gross is not None
                else None
            )
        else:
            next_cost = line.unit_cost
        next_total = (
            next_qty * next_cost * (Decimal("1") + (next_iva or _ZERO) / _HUNDRED)
            if next_cost is not None
            else line.line_total
        )
        updated.append(
            replace(
                line,
                quantity=next_qty,
                unit_cost=next_cost,
                discount_percent=next_disc,
                iva_percent=next_iva,
                line_total=next_total,
            )
        )
    return tuple(updated)


def _append_manual_lines(
    parsed: tuple[MerchandiseLine, ...],
    manual_lines: Sequence[ManualReceiptLine],
    candidates: tuple[SupplierItemCandidate, ...],
) -> tuple[tuple[MerchandiseLine, ...], dict[int, SupplierItemCandidate]]:
    """Append operator-added lines after parsed rows, validating any ``item_id`` against ``candidates``."""
    if not manual_lines:
        return parsed, {}
    by_id = {cand.item_id: cand for cand in candidates}
    appended = list(parsed)
    manual_matched: dict[int, SupplierItemCandidate] = {}
    for entry in manual_lines:
        cand: SupplierItemCandidate | None = None
        if entry.item_id is not None:
            cand = by_id.get(entry.item_id)
            if cand is None:
                raise ReceiptManualLineItemError(str(entry.item_id))
        disc = entry.discount_percent if _ZERO <= entry.discount_percent <= _HUNDRED else _ZERO
        iva = entry.iva_percent if _ZERO <= entry.iva_percent <= _HUNDRED else _ZERO
        net_cost = (
            (entry.unit_cost * (Decimal("1") - disc / _HUNDRED)).quantize(_COST_PLACES, rounding=ROUND_HALF_UP)
            if disc > _ZERO
            else entry.unit_cost
        )
        line_total = entry.quantity * net_cost * (Decimal("1") + iva / _HUNDRED)
        desc = (entry.description.strip() or (cand.name if cand is not None else "")).upper()
        idx = len(appended)
        appended.append(
            MerchandiseLine(
                page_number=0,
                line_index=idx,
                raw_text=desc,
                description=desc,
                quantity=entry.quantity,
                unit_cost=net_cost,
                uom=cand.base_uom if cand is not None else None,
                sack_weight=cand.sack_weight if cand is not None else None,
                feed_signal=cand.item_class == ITEM_CLASS_FEED_INGREDIENT if cand is not None else False,
                discount_percent=disc,
                iva_percent=iva,
                line_total=line_total,
            )
        )
        if cand is not None:
            manual_matched[idx] = cand
    return tuple(appended), manual_matched


def is_feed_receipt(intake_context: str, parsed: tuple[MerchandiseLine, ...]) -> bool:
    """Feed intake, or rows that read as feed. Only these are blocked by the totals check or offered sacks."""
    return intake_context == "feed_mill" or any(line.feed_signal for line in parsed)


def _check_fields(checked: _Checked) -> dict[str, Any]:
    """The totals-check fields of a draft result."""
    return {
        "blocking_codes": checked.blocking,
        "review_codes": checked.review,
        "total_weight_kg": checked.check.total_weight_kg,
        "estimated_iva": checked.check.estimated_iva,
        "sack_suggestion": checked.check.sack_suggestion,
        "reconciliation": checked.check.reconciliation,
    }


def _catalog_sack_kg(matched: Mapping[int, SupplierItemCandidate]) -> dict[int, Decimal]:
    """Sack weight in kg of each matched feed item, for rows that do not print theirs.

    An item whose base unit is not a mass has no weight that can be read in kg, so it is left out.
    """
    found: dict[int, Decimal] = {}
    for index, item in matched.items():
        factor = MASS_TO_KG.get(item.base_uom)
        if factor is not None and item.sack_weight is not None and item.sack_weight > 0:
            found[index] = item.sack_weight * factor
    return found


def _tenant_iva_rate(settings: TenantSettingsRepository | None, tenant_id: UUID) -> Decimal | None:
    """The tenant's configured IVA percent, or None when it is unset or zero."""
    if settings is None:
        return None
    rate = settings.get(tenant_id=tenant_id).receipt_iva_rate_percent
    return rate if rate > 0 else None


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
        item = match_supplier_item(line.description, candidates, supplier_sku=line.supplier_sku)
        if item is not None:
            found[index] = item
    return found


def _resolve_order_qty_uom(line: MerchandiseLine, item: SupplierItemCandidate) -> str:
    """Use ``sack`` or parsed mass/volume UoM for feed items when convertible, else ``item.base_uom``."""
    if item.item_class != ITEM_CLASS_FEED_INGREDIENT or line.uom is None:
        return item.base_uom
    if line.uom == "sack" and any(weight is not None and weight > 0 for weight in (item.sack_weight, line.sack_weight)):
        # The row counts sacks, so the order does too. The weight of a sack (the catalog's, else the
        # one printed on the row) turns them into the total weight.
        return "sack"
    if line.uom in MASS_TO_KG and item.base_uom in MASS_TO_KG:
        return line.uom
    if line.uom in VOLUME_TO_L and item.bulk_density is not None and item.bulk_density > 0:
        return line.uom
    return item.base_uom


def _report(  # pylint: disable=too-many-locals
    parsed: tuple[MerchandiseLine, ...],
    matched: dict[int, SupplierItemCandidate],
    check: ReceiptCheck | None = None,
    *,
    pending_by_line: Mapping[int, PendingProductProposalSnapshot] | None = None,
) -> tuple[DraftReceiptLine, ...]:
    """Catalog match status per parsed row, with its weight and how its price was settled.

    Extraction ``submission_blocked`` is enforced at PO open time, not here — so
    unmatched merchandise stays actionable for catalog registration.
    """
    weights = check.line_weights_kg if check is not None else ()
    notes = check.price_notes if check is not None else {}
    staged = pending_by_line or {}
    rows: list[DraftReceiptLine] = []
    for index, line in enumerate(parsed):
        item = matched.get(index)
        proposal = staged.get(index)
        qty_uom: str | None
        suggested_class: str | None
        if item is None and proposal is not None:
            reason = _REASON_STAGED_NEW_PRODUCT
            included = False
            qty_uom = proposal.qty_uom
            suggested_class = proposal.item_class
            suggested_sack_wt = proposal.sack_weight
        elif item is None:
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
                description=proposal.name if (item is None and proposal is not None) else line.description,
                quantity=line.quantity,
                unit_cost=line.unit_cost,
                matched_item_id=None if item is None else item.item_id,
                included=included,
                reason=reason,
                qty_uom=qty_uom,
                suggested_item_class=suggested_class,
                suggested_sack_weight=suggested_sack_wt,
                total_weight_kg=weights[index] if index < len(weights) else None,
                price_note=notes.get(index),
                production_stage=line.production_stage,
                discount_percent=line.discount_percent if line.discount_percent is not None else _ZERO,
                iva_percent=line.iva_percent if line.iva_percent is not None else _ZERO,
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
