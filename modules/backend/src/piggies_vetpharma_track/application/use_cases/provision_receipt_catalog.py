"""Create catalog products and supplier items for unmatched receipt lines."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, replace
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import CreateInventoryItemRequest
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import ProcurementRepository, PurchaseOrderLineInput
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
    _order_lines,
    _parsed_lines,
    _tax_rates,
    line_key,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.catalog.errors import DuplicateReferenceProductCodeError
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import CATALOG_MANAGE, PROCUREMENT_ORDERS
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    MerchandiseLine,
    SupplierItemCandidate,
    names_describe_same_product,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogRepository,
)

_RECEIPT_BASE_UOM = "ea"
_RECEIPT_CURRENCY = "COP"
_SHA256_PO_NUMBER = re.compile(r"^[a-f0-9]{64}$")


@dataclass(frozen=True, slots=True)
class ProvisionReceiptCatalogNames:
    """Human-readable names touched while registering unmatched receipt lines."""

    registered: tuple[str, ...] = ()
    created_products: tuple[str, ...] = ()
    reused_products: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ProvisionReceiptCatalogResult:
    """Counts from registering unmatched merchandise on the import supplier."""

    products_created: int
    items_created: int
    products_reused: int
    items_reused: int
    lines_registered: int
    names: ProvisionReceiptCatalogNames = ProvisionReceiptCatalogNames()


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
        line_index: int | None = None,
        reference_product_id: UUID | None = None,
        item_name: str | None = None,
    ) -> ProvisionReceiptCatalogResult:
        """Register missing products and supplier items for one receipt import.

        ``line_index`` limits the work to one parsed row. ``reference_product_id`` links that
        row to an existing product instead of looking one up by name. ``item_name`` replaces
        the name read from the PDF for that row, and stays with the import.
        """
        snapshot = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        return self._provision(
            context=context,
            snapshot=snapshot,
            line_index=line_index,
            reference_product_id=reference_product_id,
            item_name=item_name,
        )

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

    def _provision(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        self,
        *,
        context: AuthContext,
        snapshot: ReceiptImportSnapshot,
        line_index: int | None = None,
        reference_product_id: UUID | None = None,
        item_name: str | None = None,
    ) -> ProvisionReceiptCatalogResult:
        site_id = snapshot.destination_site_id
        supplier_id = snapshot.supplier_id
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=site_id)),
            PROCUREMENT_ORDERS,
        )
        self._authorizer.assert_any_site_ledger_write(context, CATALOG_MANAGE)
        if snapshot.document is None or snapshot.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            raise ReceiptImportStateConflictError(
                message="Catalog registration requires a reviewed receipt with a stored PDF",
                details={"state": snapshot.state},
            )
        extraction = snapshot.extraction
        # Catalog registration does not open a PO or receive stock (DEC-RI-6). Allow it
        # while assembly is still blocked so operators can create missing supplier items.
        parsed = _parsed_lines(
            extraction.lines if extraction is not None else (),
            tax_rates=_tax_rates(self._settings, context.tenant_id),
            line_names=snapshot.line_names,
        )
        if line_index is not None and not 0 <= line_index < len(parsed):
            raise ReceiptImportStateConflictError(
                message="That receipt line does not exist",
                details={"line_index": line_index},
            )
        if reference_product_id is not None and line_index is None:
            raise ReceiptImportStateConflictError(
                message="Choose the receipt line to link to the product",
            )
        reviewed_name = (item_name or "").strip().upper()
        if reviewed_name and line_index is None:
            raise ReceiptImportStateConflictError(
                message="Choose the receipt line to rename",
            )
        if reviewed_name and line_index is not None:
            self._imports.set_line_name(
                tenant_id=context.tenant_id,
                receipt_import_id=snapshot.id,
                key=line_key(parsed[line_index]),
                name=reviewed_name,
            )
            parsed = tuple(
                replace(line, description=reviewed_name) if index == line_index else line
                for index, line in enumerate(parsed)
            )
        candidates = tuple(
            SupplierItemCandidate(item_id=item_id, name=name, base_uom=base_uom)
            for item_id, name, base_uom, _reference_product_id in self._imports.list_active_supplier_items(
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
        registered_names: list[str] = []
        created_product_names: list[str] = []
        reused_product_names: list[str] = []

        try:
            for index, line in enumerate(parsed):
                if index in matched or (line_index is not None and index != line_index):
                    continue
                name = line.description.strip().upper()
                if not name:
                    continue
                product: ReferenceProductSnapshot | None
                if reference_product_id is not None:
                    product = self._catalog.get_product(
                        tenant_id=context.tenant_id,
                        product_id=reference_product_id,
                    )
                else:
                    product = (
                        self._catalog.find_active_product_by_exact_name(
                            tenant_id=context.tenant_id,
                            name=name,
                        )
                        or self._catalog.find_active_product_named_in(
                            tenant_id=context.tenant_id,
                            text=name,
                        )
                        or self._find_similar_product(tenant_id=context.tenant_id, name=name)
                    )
                if product is None:
                    product = self._create_product(
                        tenant_id=context.tenant_id,
                        name=name,
                        index=index,
                    )
                    products_created += 1
                    created_product_names.append(product.name)
                else:
                    products_reused += 1
                    reused_product_names.append(product.name)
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
                            currency=_RECEIPT_CURRENCY if line.unit_cost is not None else None,
                            created_by_user_id=context.user_id,
                        ),
                    )
                    items_created += 1
                else:
                    items_reused += 1
                lines_registered += 1
                registered_names.append(name)
            if lines_registered:
                self._extend_open_order(context=context, snapshot=snapshot, parsed=parsed)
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
            names=ProvisionReceiptCatalogNames(
                registered=tuple(registered_names),
                created_products=tuple(created_product_names),
                reused_products=tuple(reused_product_names),
            ),
        )

    def _extend_open_order(
        self,
        *,
        context: AuthContext,
        snapshot: ReceiptImportSnapshot,
        parsed: tuple[MerchandiseLine, ...],
    ) -> None:
        """Add newly matched, priced rows to the draft order already opened for this PDF."""
        if snapshot.document is None:
            return
        order = self._orders.find_purchase_order_by_number(
            tenant_id=context.tenant_id,
            po_number=snapshot.document.sha256,
        )
        if order is None:
            return
        candidates = tuple(
            SupplierItemCandidate(item_id=item_id, name=name, base_uom=base_uom)
            for item_id, name, base_uom, _reference_product_id in self._imports.list_active_supplier_items(
                tenant_id=context.tenant_id,
                supplier_id=snapshot.supplier_id,
            )
        )
        self._orders.append_draft_lines(
            tenant_id=context.tenant_id,
            purchase_order_id=order.id,
            lines=tuple(
                PurchaseOrderLineInput(
                    item_id=line.item_id,
                    line_number=line.line_number,
                    qty_ordered=line.qty_ordered,
                    qty_uom=line.qty_uom,
                    unit_cost=line.unit_cost,
                    currency=line.currency,
                )
                for line in _order_lines(parsed, _match(parsed, candidates))
            ),
        )

    def _find_similar_product(self, *, tenant_id: UUID, name: str) -> ReferenceProductSnapshot | None:
        """The one active product that differs from ``name`` only by pack wording or a small typo."""
        hits = [
            product_id
            for product_id, product_name in self._catalog.list_active_product_names(tenant_id=tenant_id)
            if names_describe_same_product(name, product_name)
        ]
        if len(hits) != 1:
            return None
        return self._catalog.get_product(tenant_id=tenant_id, product_id=hits[0])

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
