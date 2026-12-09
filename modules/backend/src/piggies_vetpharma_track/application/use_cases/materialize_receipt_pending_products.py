"""Materialize staged receipt pending products into catalog rows and PO lines on PO approval."""

from __future__ import annotations

import secrets
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import CreateInventoryItemRequest
from piggies_vetpharma_track.application.ports.procurement import (
    ProcurementRepository,
    PurchaseOrderLineInput,
)
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    PendingProductProposalSnapshot,
    ReceiptImportRepository,
)
from piggies_vetpharma_track.application.ports.reference_product import (
    CreateReferenceProductRequest,
    ReferenceProductMedical,
    ReferenceProductSnapshot,
)
from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPERVISED_SUPPLY,
)
from piggies_vetpharma_track.domain.catalog.errors import DuplicateReferenceProductCodeError
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogRepository,
)


def materialize_pending_products(  # pylint: disable=too-many-arguments,too-many-locals
    *,
    tenant_id: UUID,
    actor_user_id: UUID,
    purchase_order_id: UUID,
    po_number: str,
    supplier_id: UUID,
    existing_line_numbers: tuple[int, ...],
    imports: ReceiptImportRepository,
    orders: ProcurementRepository,
    catalog: SqlAlchemyCatalogRepository,
) -> tuple[PendingProductProposalSnapshot, ...]:
    """Create/reuse catalog products + supplier items for staged proposals and append PO lines.

    Runs inside the caller's active UnitOfWork transaction (no commit here) so that PO
    confirmation, catalog creation, PO line insertion, and optional auto-receiving succeed
    or roll back atomically.
    """
    proposals = imports.list_pending_products_by_document_sha256(
        tenant_id=tenant_id,
        sha256=po_number,
        status="pending",
    )
    if not proposals:
        return ()

    active_products = {
        product_name.strip().lower(): product_id
        for product_id, product_name in catalog.list_active_product_names(tenant_id=tenant_id)
    }
    supplier_items = {
        cand.reference_product_id: cand.item_id
        for cand in imports.list_supplier_catalog_candidates(
            tenant_id=tenant_id,
            supplier_id=supplier_id,
        )
        if cand.reference_product_id is not None
    }

    next_line_number = max(existing_line_numbers, default=0) + 1
    new_lines: list[PurchaseOrderLineInput] = []

    for proposal in proposals:
        product = _ensure_product(
            catalog=catalog,
            tenant_id=tenant_id,
            proposal=proposal,
            active_products=active_products,
        )
        item_id = supplier_items.get(product.id)
        if item_id is None:
            created_item = catalog.create_item(
                tenant_id=tenant_id,
                request=CreateInventoryItemRequest(
                    reference_product_id=product.id,
                    code=_receipt_item_code(),
                    name=proposal.name,
                    supplier_id=supplier_id,
                    unit_price=proposal.unit_cost,
                    currency=proposal.currency,
                    sack_weight=proposal.sack_weight,
                    created_by_user_id=actor_user_id,
                ),
            )
            item_id = created_item.id
            supplier_items[product.id] = item_id

        new_lines.append(
            PurchaseOrderLineInput(
                item_id=item_id,
                line_number=next_line_number,
                qty_ordered=proposal.qty_ordered,
                qty_uom=proposal.qty_uom,
                unit_cost=proposal.unit_cost,
                currency=proposal.currency,
            )
        )
        next_line_number += 1
        imports.mark_pending_product_materialized(
            tenant_id=tenant_id,
            proposal_id=proposal.id,
            product_id=product.id,
            item_id=item_id,
        )

    if new_lines:
        orders.append_draft_lines(
            tenant_id=tenant_id,
            purchase_order_id=purchase_order_id,
            lines=tuple(new_lines),
        )
    return proposals


def _ensure_product(
    *,
    catalog: SqlAlchemyCatalogRepository,
    tenant_id: UUID,
    proposal: PendingProductProposalSnapshot,
    active_products: dict[str, UUID],
) -> ReferenceProductSnapshot:
    key = proposal.name.strip().lower()
    existing_id = active_products.get(key)
    if existing_id is not None:
        return catalog.get_product(tenant_id=tenant_id, product_id=existing_id)

    medical: ReferenceProductMedical | None = None
    if proposal.item_class == ITEM_CLASS_MEDICAL_PRODUCT:
        medical = ReferenceProductMedical(
            requires_vfd=proposal.requires_vfd,
            withdrawal_days=proposal.withdrawal_days,
            storage_condition=proposal.storage_condition,
            controlled_schedule=None,
            active_ingredient=proposal.active_ingredient,
        )
    elif proposal.item_class == ITEM_CLASS_SUPERVISED_SUPPLY:
        medical = ReferenceProductMedical(
            requires_vfd=proposal.requires_vfd,
            active_ingredient=proposal.active_ingredient,
        )

    for _attempt in range(4):
        try:
            created = catalog.create_product(
                tenant_id=tenant_id,
                request=CreateReferenceProductRequest(
                    code=_receipt_product_code(),
                    name=proposal.name,
                    item_class=proposal.item_class,
                    base_uom=proposal.base_uom,
                    bulk_density=(proposal.bulk_density if proposal.item_class == ITEM_CLASS_FEED_INGREDIENT else None),
                    medical=medical,
                ),
            )
            active_products[key] = created.id
            return created
        except DuplicateReferenceProductCodeError:
            continue
    raise ReceiptImportStateConflictError(message="Could not generate a unique product code")


def _receipt_product_code() -> str:
    return f"RCP-{secrets.token_hex(4).upper()}"


def _receipt_item_code() -> str:
    return f"RCI-{secrets.token_hex(4).upper()}"
