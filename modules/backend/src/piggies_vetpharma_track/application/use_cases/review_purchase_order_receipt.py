"""Read-only view of the receipt behind a purchase order: parsed rows and printed totals."""

from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import ProcurementRepository
from piggies_vetpharma_track.application.ports.receipt_intelligence import ReceiptImportRepository
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    DraftReceiptLine,
    _match,
    _parsed_lines,
    _report,
    _run_checks,
    _tax_rates,
    _tenant_iva_rate,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import PROCUREMENT_ORDERS
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import SupplierItemCandidate

_SHA256_PO_NUMBER = re.compile(r"^[a-f0-9]{64}$")


@dataclass(frozen=True, slots=True)
class ReceiptTotal:
    """One printed total, kept as the text the supplier printed."""

    label: str
    amount_text: str


@dataclass(frozen=True, slots=True)
class PurchaseOrderReceiptReview:
    """Parsed receipt rows and totals for one order. Empty when the order has no receipt."""

    receipt_import_id: UUID | None
    lines: tuple[DraftReceiptLine, ...]
    totals: tuple[ReceiptTotal, ...]


_EMPTY = PurchaseOrderReceiptReview(receipt_import_id=None, lines=(), totals=())


class ReviewPurchaseOrderReceiptHandler:
    """Show what a receipt-backed order was built from. Never creates or changes anything."""

    def __init__(
        self,
        *,
        imports: ReceiptImportRepository,
        orders: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        settings: TenantSettingsRepository | None = None,
    ) -> None:
        self._imports = imports
        self._orders = orders
        self._authorizer = authorizer
        self._settings = settings

    def handle(self, *, context: AuthContext, purchase_order_id: UUID) -> PurchaseOrderReceiptReview:
        """Return the parse report and totals, or an empty review for orders without a receipt."""
        po = self._orders.get_purchase_order(tenant_id=context.tenant_id, purchase_order_id=purchase_order_id)
        if not _SHA256_PO_NUMBER.fullmatch(po.po_number):
            return _EMPTY
        import_id = self._imports.find_import_id_by_document_sha256(
            tenant_id=context.tenant_id,
            sha256=po.po_number,
        )
        if import_id is None:
            return _EMPTY
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            PROCUREMENT_ORDERS,
        )
        extraction = snapshot.extraction
        if extraction is None:
            return PurchaseOrderReceiptReview(receipt_import_id=import_id, lines=(), totals=())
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
        parsed = _parsed_lines(
            extraction.lines,
            tax_rates=_tax_rates(self._settings, context.tenant_id),
            line_names=snapshot.line_names,
        )
        matched = _match(parsed, candidates)
        checked = _run_checks(
            extraction,
            parsed,
            matched,
            intake_context=snapshot.intake_context,
            iva_rate=_tenant_iva_rate(self._settings, context.tenant_id),
            total_formula=self._orders.get_supplier_receipt_total_formula(
                tenant_id=context.tenant_id,
                supplier_id=snapshot.supplier_id,
            ),
        )
        report = _report(checked.lines, matched, checked.check)
        totals = tuple(
            ReceiptTotal(label=total.label, amount_text=total.amount_text)
            for total in extraction.totals
            if total.amount_text
        )
        return PurchaseOrderReceiptReview(receipt_import_id=import_id, lines=report, totals=totals)
