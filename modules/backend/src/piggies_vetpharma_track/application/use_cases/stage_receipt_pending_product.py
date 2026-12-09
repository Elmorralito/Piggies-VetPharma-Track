"""Stage new catalog product proposals from receipt intake until PO approval."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    PendingProductProposalSnapshot,
    PendingProductProposalWrite,
    ReceiptImportRepository,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    _match,
    _parsed_lines,
    _run_checks,
    _tax_rates,
    _tenant_iva_rate,
    is_feed_receipt,
)
from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPERVISED_SUPPLY,
    ITEM_CLASS_SUPPLY,
)
from piggies_vetpharma_track.domain.feed_mill import MASS_TO_KG
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import PROCUREMENT_ORDERS
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import SupplierItemCandidate
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import mark_as_sacks

_VALID_ITEM_CLASSES = frozenset(
    {
        ITEM_CLASS_SUPPLY,
        ITEM_CLASS_FEED_INGREDIENT,
        ITEM_CLASS_SUPERVISED_SUPPLY,
        ITEM_CLASS_MEDICAL_PRODUCT,
    }
)
_RECEIPT_CURRENCY = "COP"


@dataclass(frozen=True, slots=True)
class StageReceiptPendingProductCommand:  # pylint: disable=too-many-instance-attributes
    """Input to stage or update one pending new catalog product on an unmatched receipt line."""

    receipt_import_id: UUID
    line_index: int
    name: str
    item_class: str = ITEM_CLASS_SUPPLY
    base_uom: str = "ea"
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    requires_vfd: bool = False
    withdrawal_days: int = 0
    storage_condition: str = "ambient"
    active_ingredient: str | None = None
    raw_text: str | None = None
    confirmed_sack_kg: Decimal | None = None


class StageReceiptPendingProductHandler:
    """Stage a new product proposal on a receipt line without writing to the catalog."""

    def __init__(
        self,
        *,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        settings: TenantSettingsRepository | None = None,
    ) -> None:
        self._imports = imports
        self._authorizer = authorizer
        self._uow = uow
        self._settings = settings

    def handle(  # pylint: disable=too-many-locals
        self,
        *,
        context: AuthContext,
        command: StageReceiptPendingProductCommand,
    ) -> PendingProductProposalSnapshot:
        """Validate the receipt line and persist a pending product proposal."""
        snapshot = self._imports.get(
            tenant_id=context.tenant_id,
            receipt_import_id=command.receipt_import_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            PROCUREMENT_ORDERS,
        )
        if snapshot.document is None or snapshot.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            raise ReceiptImportStateConflictError(
                message="Staging a pending product requires a reviewed receipt with a stored PDF",
                details={"state": snapshot.state},
            )
        clean_name = command.name.strip()
        if not clean_name:
            raise ReceiptImportStateConflictError(message="Product name is required")
        if command.item_class not in _VALID_ITEM_CLASSES:
            raise ReceiptImportStateConflictError(
                message="Unsupported product class",
                details={"item_class": command.item_class},
            )
        clean_uom = command.base_uom.strip()
        if not clean_uom:
            raise ReceiptImportStateConflictError(message="Base unit of measure is required")

        extraction = snapshot.extraction
        parsed = _parsed_lines(
            extraction.lines if extraction is not None else (),
            tax_rates=_tax_rates(self._settings, context.tenant_id),
            line_names=snapshot.line_names,
        )
        if command.confirmed_sack_kg is not None and is_feed_receipt(snapshot.intake_context, parsed):
            parsed = mark_as_sacks(parsed, command.confirmed_sack_kg)
        if not 0 <= command.line_index < len(parsed):
            raise ReceiptImportStateConflictError(
                message="That receipt line does not exist",
                details={"line_index": command.line_index},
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
        matched = _match(parsed, candidates)
        priced = _run_checks(
            extraction,
            parsed,
            matched,
            intake_context=snapshot.intake_context,
            iva_rate=_tenant_iva_rate(self._settings, context.tenant_id),
        ).lines
        line = priced[command.line_index]
        qty_uom = _resolve_staged_qty_uom(
            line_uom=line.uom,
            base_uom=clean_uom,
            item_class=command.item_class,
            sack_weight=command.sack_weight if command.sack_weight is not None else line.sack_weight,
        )
        unit_cost = line.unit_cost if line.unit_cost is not None else Decimal("0")
        raw_text = (command.raw_text or line.description).strip() or clean_name
        active_ingredient = (command.active_ingredient or "").strip() or None
        storage_condition = (command.storage_condition or "ambient").strip() or "ambient"

        try:
            saved = self._imports.upsert_pending_product(
                tenant_id=context.tenant_id,
                receipt_import_id=command.receipt_import_id,
                proposal=PendingProductProposalWrite(
                    line_index=command.line_index,
                    raw_text=raw_text,
                    name=clean_name,
                    item_class=command.item_class,
                    base_uom=clean_uom,
                    sack_weight=command.sack_weight,
                    bulk_density=command.bulk_density,
                    requires_vfd=bool(command.requires_vfd),
                    withdrawal_days=max(0, int(command.withdrawal_days)),
                    storage_condition=storage_condition,
                    active_ingredient=active_ingredient,
                    qty_ordered=line.quantity,
                    qty_uom=qty_uom,
                    unit_cost=unit_cost,
                    currency=_RECEIPT_CURRENCY,
                    created_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return saved


class DeleteReceiptPendingProductHandler:
    """Remove a staged pending product proposal while the receipt PO is unconfirmed."""

    def __init__(
        self,
        *,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._imports = imports
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        receipt_import_id: UUID,
        proposal_id: UUID,
    ) -> bool:
        """Delete one pending proposal if the receipt import is still editable."""
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            PROCUREMENT_ORDERS,
        )
        if snapshot.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            raise ReceiptImportStateConflictError(
                message="Pending products can only be removed before PO approval",
                details={"state": snapshot.state},
            )
        try:
            deleted = self._imports.delete_pending_product(
                tenant_id=context.tenant_id,
                receipt_import_id=receipt_import_id,
                proposal_id=proposal_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return deleted


def _resolve_staged_qty_uom(
    *,
    line_uom: str | None,
    base_uom: str,
    item_class: str,
    sack_weight: Decimal | None,
) -> str:
    if item_class != ITEM_CLASS_FEED_INGREDIENT or line_uom is None:
        return base_uom
    if line_uom == "sack" and sack_weight is not None and sack_weight > 0:
        return "sack"
    if line_uom in MASS_TO_KG and base_uom in MASS_TO_KG:
        return line_uom
    return base_uom
