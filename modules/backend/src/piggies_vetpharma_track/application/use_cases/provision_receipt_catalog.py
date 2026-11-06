"""Create catalog products and supplier items for unmatched receipt lines."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import CreateInventoryItemRequest
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import ProcurementRepository
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    ReceiptImportRepository,
    ReceiptImportSnapshot,
)
from piggies_vetpharma_track.application.ports.reference_product import (
    CreateReferenceProductRequest,
    ReferenceProductSnapshot,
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
    _tax_rates,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.catalog.errors import DuplicateReferenceProductCodeError
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import CATALOG_MANAGE, PROCUREMENT_ORDERS
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import STATE_NEEDS_REVIEW
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import SupplierItemCandidate
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogRepository,
)

_RECEIPT_BASE_UOM = "ea"
_RECEIPT_CURRENCY = "COP"
_SHA256_PO_NUMBER = re.compile(r"^[a-f0-9]{64}$")


@dataclass(frozen=True, slots=True)
class ProvisionReceiptCatalogResult:
    """Counts from registering unmatched merchandise on the import supplier."""

    products_created: int
    items_created: int
    products_reused: int
    items_reused: int
    lines_registered: int


class ProvisionReceiptCatalogHandler:
    """Ensure supplier items exist for parsed lines that did not match the catalog."""

    def __init__(
        self,
        *,
        imports: ReceiptImportRepository,
        orders: ProcurementRepository,
        catalog: SqlAlchemyCatalogRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uom: UomCompatibilityService,
        uow: UnitOfWork,
        settings: TenantSettingsRepository | None = None,
    ) -> None:
        self._imports = imports
        self._orders = orders
        self._catalog = catalog
        self._authorizer = authorizer
        self._uom = uom
        self._uow = uow
        self._settings = settings

    def handle_for_import(
        self,
        *,
        context: AuthContext,
        receipt_import_id: UUID,
    ) -> ProvisionReceiptCatalogResult:
        """Register missing products and supplier items for one receipt import."""
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        return self._provision(context=context, snapshot=snapshot)

    def handle_for_purchase_order(
        self,
        *,
        context: AuthContext,
        purchase_order_id: UUID,
    ) -> ProvisionReceiptCatalogResult:
        """Resolve a receipt-backed PO by its SHA-256 po_number and register catalog rows."""
        po = self._orders.get_purchase_order(tenant_id=context.tenant_id, purchase_order_id=purchase_order_id)
        if not _SHA256_PO_NUMBER.fullmatch(po.po_number):
            return ProvisionReceiptCatalogResult(0, 0, 0, 0, 0)
        import_id = self._imports.find_import_id_by_document_sha256(
            tenant_id=context.tenant_id,
            sha256=po.po_number,
        )
        if import_id is None:
            return ProvisionReceiptCatalogResult(0, 0, 0, 0, 0)
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=import_id)
        return self._provision(context=context, snapshot=snapshot)

    def _provision(  # pylint: disable=too-many-locals
        self,
        *,
        context: AuthContext,
        snapshot: ReceiptImportSnapshot,
    ) -> ProvisionReceiptCatalogResult:
        site_id = snapshot.destination_site_id
        supplier_id = snapshot.supplier_id
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=site_id)),
            PROCUREMENT_ORDERS,
        )
        self._authorizer.assert_any_site_ledger_write(context, CATALOG_MANAGE)
        if snapshot.document is None or snapshot.state != STATE_NEEDS_REVIEW:
            raise ReceiptImportStateConflictError(
                message="Catalog registration requires a reviewed receipt with a stored PDF",
                details={"state": snapshot.state},
            )
        extraction = snapshot.extraction
        if extraction is not None and extraction.submission_blocked:
            raise ReceiptImportStateConflictError(
                message="Catalog registration is blocked until extraction boundaries are clear",
            )
        parsed = _parsed_lines(
            extraction.lines if extraction is not None else (),
            tax_rates=_tax_rates(self._settings, context.tenant_id),
        )
        candidates = tuple(
            SupplierItemCandidate(item_id=item_id, name=name, base_uom=base_uom)
            for item_id, name, base_uom in self._imports.list_active_supplier_items(
                tenant_id=context.tenant_id,
                supplier_id=supplier_id,
            )
        )
        matched = _match(parsed, candidates)
        self._uom.assert_base_uom(tenant_id=context.tenant_id, base_uom=_RECEIPT_BASE_UOM)

        products_created = 0
        items_created = 0
        products_reused = 0
        items_reused = 0
        lines_registered = 0

        try:
            for index, line in enumerate(parsed):
                if index in matched or line.unit_cost is None:
                    continue
                name = line.description.strip()
                if not name:
                    continue
                product = self._catalog.find_active_product_by_exact_name(
                    tenant_id=context.tenant_id,
                    name=name,
                )
                if product is None:
                    product = self._create_product(
                        tenant_id=context.tenant_id,
                        name=name,
                        index=index,
                    )
                    products_created += 1
                else:
                    products_reused += 1
                existing_item = self._catalog.find_active_supplier_item_for_product(
                    tenant_id=context.tenant_id,
                    supplier_id=supplier_id,
                    reference_product_id=product.id,
                )
                if existing_item is None:
                    self._catalog.create_item(
                        tenant_id=context.tenant_id,
                        request=CreateInventoryItemRequest(
                            reference_product_id=product.id,
                            name=name,
                            supplier_id=supplier_id,
                            unit_price=line.unit_cost,
                            currency=_RECEIPT_CURRENCY,
                            created_by_user_id=context.user_id,
                        ),
                    )
                    items_created += 1
                else:
                    items_reused += 1
                lines_registered += 1
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return ProvisionReceiptCatalogResult(
            products_created=products_created,
            items_created=items_created,
            products_reused=products_reused,
            items_reused=items_reused,
            lines_registered=lines_registered,
        )

    def _create_product(self, *, tenant_id: UUID, name: str, index: int) -> ReferenceProductSnapshot:
        for _attempt in range(4):
            code = _receipt_product_code()
            try:
                return self._catalog.create_product(
                    tenant_id=tenant_id,
                    request=CreateReferenceProductRequest(
                        code=code,
                        name=name,
                        item_class=ITEM_CLASS_SUPPLY,
                        base_uom=_RECEIPT_BASE_UOM,
                    ),
                )
            except DuplicateReferenceProductCodeError:
                continue
        raise DuplicateReferenceProductCodeError(details={"name": name})


def _receipt_product_code() -> str:
    """Internal 8-hex ID. The product name carries the human identity."""
    return secrets.token_hex(4)
