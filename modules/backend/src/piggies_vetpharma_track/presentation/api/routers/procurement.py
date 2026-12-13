"""Purchase-order and supplier HTTP routes (FR-3.1 / FR-3.2 / FR-3.3)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.procurement import (
    PurchaseOrderDetail,
    PurchaseOrderLineSnapshot,
    SupplierContactRecord,
    SupplierSnapshot,
)
from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import ReceiptValuation
from piggies_vetpharma_track.application.ports.receipt_intelligence import PendingProductProposalSnapshot
from piggies_vetpharma_track.application.use_cases.manage_procurement import (
    CancelPurchaseOrderCommand,
    CancelPurchaseOrderHandler,
    CancelPurchaseOrderLineCommand,
    CancelPurchaseOrderLineHandler,
    ConfirmPurchaseOrderCommand,
    ConfirmPurchaseOrderHandler,
    CreatePurchaseOrderCommand,
    CreatePurchaseOrderHandler,
    CreatePurchaseOrderLineCommand,
    CreateSupplierCommand,
    CreateSupplierHandler,
    DeleteSupplierCommand,
    DeleteSupplierHandler,
    GetPurchaseOrderCommand,
    GetPurchaseOrderHandler,
    ListPurchaseOrdersCommand,
    ListPurchaseOrdersHandler,
    ListSuppliersCommand,
    ListSuppliersHandler,
    UpdateDraftPurchaseOrderCommand,
    UpdateDraftPurchaseOrderHandler,
    UpdateSupplierCommand,
    UpdateSupplierHandler,
)
from piggies_vetpharma_track.application.use_cases.provision_receipt_catalog import (
    ProvisionReceiptCatalogHandler,
)
from piggies_vetpharma_track.application.use_cases.receive_purchase_order_line import (
    ReceivePurchaseOrderLineCommand,
    ReceivePurchaseOrderLineHandler,
)
from piggies_vetpharma_track.application.use_cases.review_purchase_order_receipt import (
    ReviewPurchaseOrderReceiptHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.procurement.event_dating import is_receipt_backed_po_number
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import ReceiptTotalFormula
from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_import import (
    SqlAlchemyReceiptImportRepository,
)
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_cancel_purchase_order_handler,
    get_cancel_purchase_order_line_handler,
    get_confirm_purchase_order_handler,
    get_create_purchase_order_handler,
    get_create_supplier_handler,
    get_delete_supplier_handler,
    get_get_purchase_order_handler,
    get_idempotency_gate,
    get_list_purchase_orders_handler,
    get_list_suppliers_handler,
    get_provision_receipt_catalog_handler,
    get_receive_purchase_order_line_handler,
    get_review_purchase_order_receipt_handler,
    get_tenant_db_session,
    get_update_draft_purchase_order_handler,
    get_update_supplier_handler,
    require_procurement_route,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time
from piggies_vetpharma_track.presentation.api.schemas.procurement import (
    ReceivePurchaseOrderLineRequestBody,
    ReceivePurchaseOrderLineResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.procurement_ops import (
    CancelPurchaseOrderLineRequestBody,
    CancelPurchaseOrderRequestBody,
    ConfirmPurchaseOrderRequestBody,
    CreatePurchaseOrderRequestBody,
    CreateSupplierRequestBody,
    PurchaseOrderDetailResponse,
    PurchaseOrderLineReceiptResponse,
    PurchaseOrderLineResponse,
    PurchaseOrderListResponse,
    PurchaseOrderSummaryResponse,
    ReceiptTotalFormulaPayload,
    SupplierContactBody,
    SupplierContactResponse,
    SupplierIdentifierTypeOption,
    SupplierListResponse,
    SupplierResponse,
    UpdatePurchaseOrderRequestBody,
    UpdateSupplierRequestBody,
)
from piggies_vetpharma_track.presentation.api.schemas.receipt_imports import (
    PendingProductProposalResponse,
    ProvisionReceiptCatalogResponse,
    PurchaseOrderReceiptReviewResponse,
    ReceiptDraftLineResponse,
    ReceiptTotalResponse,
)

router = APIRouter(
    prefix="/v1/procurement",
    tags=["procurement"],
    dependencies=[Depends(require_procurement_route)],
)


def _po_line_response(line: PurchaseOrderLineSnapshot) -> PurchaseOrderLineResponse:
    return PurchaseOrderLineResponse(
        line_id=line.line_id,
        line_number=line.line_number,
        item_id=line.item_id,
        qty_ordered=line.qty_ordered,
        qty_uom=line.qty_uom,
        unit_cost=line.unit_cost,
        currency=line.currency,
        qty_received=line.qty_received,
        line_status=line.line_status,
        cancelled_at=line.cancelled_at,
        receipts=[
            PurchaseOrderLineReceiptResponse(
                receipt_id=receipt.receipt_id,
                quantity=receipt.quantity,
                qty_uom=receipt.qty_uom,
                received_at=receipt.received_at,
                input_transaction_id=receipt.input_transaction_id,
                already_corrected=receipt.already_corrected,
            )
            for receipt in line.receipts
        ],
    )


def _po_detail_response(
    detail: PurchaseOrderDetail,
    *,
    pending_products: tuple[PendingProductProposalSnapshot, ...] = (),
) -> PurchaseOrderDetailResponse:
    return PurchaseOrderDetailResponse(
        id=detail.id,
        supplier_id=detail.supplier_id,
        destination_site_id=detail.destination_site_id,
        po_number=detail.po_number,
        confirmed_at=detail.confirmed_at,
        status=detail.status,
        lines=[_po_line_response(line) for line in detail.lines],
        supplier_invoice_ref=detail.supplier_invoice_ref,
        cancelled_at=detail.cancelled_at,
        purchase_request_id=detail.purchase_request_id,
        created_at=detail.created_at,
        invoice_date=detail.invoice_date,
        author_email=detail.author_email,
        author_display_name=detail.author_display_name,
        pending_products=[
            PendingProductProposalResponse(
                id=item.id,
                receipt_import_id=item.receipt_import_id,
                line_index=item.line_index,
                raw_text=item.raw_text,
                name=item.name,
                item_class=item.item_class,  # type: ignore[arg-type]
                base_uom=item.base_uom,
                sack_weight=item.sack_weight,
                bulk_density=item.bulk_density,
                requires_vfd=item.requires_vfd,
                withdrawal_days=item.withdrawal_days,
                storage_condition=item.storage_condition,
                active_ingredient=item.active_ingredient,
                qty_ordered=item.qty_ordered,
                qty_uom=item.qty_uom,
                unit_cost=item.unit_cost,
                currency=item.currency,
                status=item.status,  # type: ignore[arg-type]
                materialized_product_id=item.materialized_product_id,
                materialized_item_id=item.materialized_item_id,
                created_at=item.created_at,
            )
            for item in pending_products
        ],
    )


def _contact_records(contacts: list[SupplierContactBody] | None) -> tuple[SupplierContactRecord, ...]:
    if not contacts:
        return ()
    return tuple(
        SupplierContactRecord(
            name=item.name,
            phone=item.phone,
            email=item.email,
            webpage=item.webpage,
            is_primary=item.is_primary,
        )
        for item in contacts
    )


def _supplier_response(item: SupplierSnapshot) -> SupplierResponse:
    return SupplierResponse(
        id=item.id,
        code=item.code,
        name=item.name,
        is_active=item.is_active,
        identification_number=item.identification_number,
        identifier_type_id=item.identifier_type_id,
        identifier_type_code=item.identifier_type_code,
        identifier_type_name=item.identifier_type_name,
        identifier_type_name_es=item.identifier_type_name_es,
        industry=item.industry,
        created_at=item.created_at,
        author_email=item.author_email,
        author_display_name=item.author_display_name,
        receipt_total_formula=ReceiptTotalFormulaPayload(
            discount_sign=item.receipt_total_formula.discount_sign,
            retention_sign=item.receipt_total_formula.retention_sign,
            iva_sign=item.receipt_total_formula.iva_sign,
        ),
        contacts=[
            SupplierContactResponse(
                name=contact.name,
                phone=contact.phone,
                email=contact.email,
                webpage=contact.webpage,
                is_primary=contact.is_primary,
            )
            for contact in item.contacts
        ],
    )


@router.get("/suppliers", response_model=SupplierListResponse)
def list_suppliers(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListSuppliersHandler, Depends(get_list_suppliers_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    profile: Annotated[bool, Query()] = False,
) -> SupplierListResponse:
    """List suppliers. Contacts and industries load only when profile is true."""
    result = handler.handle(
        context=context,
        command=ListSuppliersCommand(limit=limit, cursor=cursor, include_profile=profile),
    )
    return SupplierListResponse(
        items=[_supplier_response(item) for item in result.page.items],
        industries=list(result.industries),
        identifier_types=[
            SupplierIdentifierTypeOption(
                id=item.id,
                code=item.code,
                name=item.name,
                name_es=item.name_es,
                data_type=item.data_type,
                is_active=item.is_active,
            )
            for item in result.identifier_types
        ],
        next_cursor=result.page.next_cursor,
        limit=limit,
    )


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    body: CreateSupplierRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateSupplierHandler, Depends(get_create_supplier_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SupplierResponse | JSONResponse:
    """Create a supplier (Idempotency-Key required)."""

    def execute() -> tuple[int, SupplierResponse]:
        result = handler.handle(
            context=context,
            command=CreateSupplierCommand(
                code=body.code,
                name=body.name,
                identification_number=body.identification_number,
                identifier_type_id=body.identifier_type_id,
                industry=body.industry,
                contacts=_contact_records(body.contacts),
                receipt_total_formula=ReceiptTotalFormula(
                    discount_sign=body.receipt_total_formula.discount_sign,
                    retention_sign=body.receipt_total_formula.retention_sign,
                    iva_sign=body.receipt_total_formula.iva_sign,
                ),
            ),
        )
        return status.HTTP_201_CREATED, _supplier_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: UUID,
    body: UpdateSupplierRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateSupplierHandler, Depends(get_update_supplier_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SupplierResponse | JSONResponse:
    """Update a supplier. Omitted profile fields stay unchanged (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "supplier_id": str(supplier_id)}
    fields = body.model_fields_set

    def execute() -> tuple[int, SupplierResponse]:
        result = handler.handle(
            context=context,
            command=UpdateSupplierCommand(
                supplier_id=supplier_id,
                name=body.name,
                is_active=body.is_active,
                identification_number=body.identification_number,
                set_identification_number="identification_number" in fields,
                identifier_type_id=body.identifier_type_id,
                set_identifier_type="identifier_type_id" in fields,
                industry=body.industry,
                set_industry="industry" in fields,
                contacts=_contact_records(body.contacts) if "contacts" in fields else None,
                receipt_total_formula=(
                    ReceiptTotalFormula(
                        discount_sign=body.receipt_total_formula.discount_sign,
                        retention_sign=body.receipt_total_formula.retention_sign,
                        iva_sign=body.receipt_total_formula.iva_sign,
                    )
                    if body.receipt_total_formula is not None
                    else None
                ),
            ),
        )
        return status.HTTP_200_OK, _supplier_response(result)

    return gate.run(payload=payload, execute=execute)


class DeletedSupplierResponse(BaseModel):
    """Id of a hard-deleted supplier."""

    deleted: UUID


@router.delete("/suppliers/{supplier_id}", response_model=DeletedSupplierResponse)
def delete_supplier(
    supplier_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeleteSupplierHandler, Depends(get_delete_supplier_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> DeletedSupplierResponse | JSONResponse:
    """Hard-delete an unused supplier (Idempotency-Key required)."""

    def execute() -> tuple[int, DeletedSupplierResponse]:
        handler.handle(
            context=context,
            command=DeleteSupplierCommand(supplier_id=supplier_id),
        )
        return status.HTTP_200_OK, DeletedSupplierResponse(deleted=supplier_id)

    return gate.run(payload={"supplier_id": str(supplier_id)}, execute=execute)


@router.get("/purchase-orders", response_model=PurchaseOrderListResponse)
def list_purchase_orders(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListPurchaseOrdersHandler, Depends(get_list_purchase_orders_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    include_lines: Annotated[bool, Query()] = False,
) -> PurchaseOrderListResponse:
    """List purchase order summaries, cursor-paginated.

    Pass ``include_lines=true`` to embed line rows (one round-trip for charts / receive).
    """
    result = handler.handle(
        context=context,
        command=ListPurchaseOrdersCommand(limit=limit, cursor=cursor, include_lines=include_lines),
    )
    return PurchaseOrderListResponse(
        items=[
            PurchaseOrderSummaryResponse(
                id=item.id,
                supplier_id=item.supplier_id,
                destination_site_id=item.destination_site_id,
                po_number=item.po_number,
                confirmed_at=item.confirmed_at,
                status=item.status,
                supplier_invoice_ref=item.supplier_invoice_ref,
                cancelled_at=item.cancelled_at,
                purchase_request_id=item.purchase_request_id,
                created_at=item.created_at,
                invoice_date=item.invoice_date,
                author_email=item.author_email,
                author_display_name=item.author_display_name,
                receipt_filename=item.receipt_filename,
                line_count=item.line_count,
                lines=([_po_line_response(line) for line in item.lines] if item.lines is not None else None),
            )
            for item in result.items
        ],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.get("/purchase-orders/{purchase_order_id}", response_model=PurchaseOrderDetailResponse)
def get_purchase_order(
    purchase_order_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetPurchaseOrderHandler, Depends(get_get_purchase_order_handler)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> PurchaseOrderDetailResponse:
    """Get a purchase order with its lines."""
    result = handler.handle(
        context=context,
        command=GetPurchaseOrderCommand(purchase_order_id=purchase_order_id),
    )
    pending_products: tuple[PendingProductProposalSnapshot, ...] = ()
    if result.confirmed_at is None and result.cancelled_at is None and is_receipt_backed_po_number(result.po_number):
        pending_products = SqlAlchemyReceiptImportRepository(session).list_pending_products_by_document_sha256(
            tenant_id=context.tenant_id,
            sha256=result.po_number,
            status="pending",
        )
    return _po_detail_response(result, pending_products=pending_products)


@router.post(
    "/purchase-orders",
    response_model=PurchaseOrderDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_purchase_order(
    body: CreatePurchaseOrderRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreatePurchaseOrderHandler, Depends(get_create_purchase_order_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseOrderDetailResponse | JSONResponse:
    """Create a purchase order with lines (Idempotency-Key required)."""

    def execute() -> tuple[int, PurchaseOrderDetailResponse]:
        result = handler.handle(
            context=context,
            command=CreatePurchaseOrderCommand(
                supplier_id=body.supplier_id,
                destination_site_id=body.destination_site_id,
                po_number=body.po_number,
                lines=tuple(
                    CreatePurchaseOrderLineCommand(
                        item_id=line.item_id,
                        line_number=line.line_number,
                        qty_ordered=line.qty_ordered,
                        qty_uom=line.qty_uom,
                        unit_cost=line.unit_cost,
                        currency=line.currency,
                    )
                    for line in body.lines
                ),
                supplier_invoice_ref=body.supplier_invoice_ref,
            ),
        )
        return status.HTTP_201_CREATED, _po_detail_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch(
    "/purchase-orders/{purchase_order_id}",
    response_model=PurchaseOrderDetailResponse,
)
def update_draft_purchase_order(
    purchase_order_id: UUID,
    body: UpdatePurchaseOrderRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        UpdateDraftPurchaseOrderHandler,
        Depends(get_update_draft_purchase_order_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseOrderDetailResponse | JSONResponse:
    """Update a draft purchase order's supplier invoice ref (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "purchase_order_id": str(purchase_order_id)}

    def execute() -> tuple[int, PurchaseOrderDetailResponse]:
        result = handler.handle(
            context=context,
            command=UpdateDraftPurchaseOrderCommand(
                purchase_order_id=purchase_order_id,
                supplier_invoice_ref=body.supplier_invoice_ref,
                invoice_date=body.invoice_date,
                destination_site_id=body.destination_site_id,
                fields=frozenset(body.model_fields_set),
            ),
        )
        return status.HTTP_200_OK, _po_detail_response(result)

    return gate.run(payload=payload, execute=execute)


@router.get(
    "/purchase-orders/{purchase_order_id}/receipt-review",
    response_model=PurchaseOrderReceiptReviewResponse,
)
def review_purchase_order_receipt(
    purchase_order_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ReviewPurchaseOrderReceiptHandler, Depends(get_review_purchase_order_receipt_handler)],
) -> PurchaseOrderReceiptReviewResponse:
    """Show the parsed receipt rows and printed totals behind an order. Read-only."""
    result = handler.handle(context=context, purchase_order_id=purchase_order_id)
    return PurchaseOrderReceiptReviewResponse(
        receipt_import_id=result.receipt_import_id,
        lines=[
            ReceiptDraftLineResponse(
                description=line.description,
                quantity=line.quantity,
                unit_cost=line.unit_cost,
                matched_item_id=line.matched_item_id,
                included=line.included,
                reason=line.reason,
                production_stage=line.production_stage,
                discount_percent=line.discount_percent,
                iva_percent=line.iva_percent,
            )
            for line in result.lines
        ],
        totals=[ReceiptTotalResponse(label=total.label, amount_text=total.amount_text) for total in result.totals],
    )


@router.post(
    "/purchase-orders/{purchase_order_id}/catalog-lines",
    response_model=ProvisionReceiptCatalogResponse,
)
def provision_purchase_order_catalog(
    purchase_order_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ProvisionReceiptCatalogHandler, Depends(get_provision_receipt_catalog_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ProvisionReceiptCatalogResponse | JSONResponse:
    """Register missing catalog rows for a receipt-backed draft order (SHA-256 po_number)."""
    payload = {"purchase_order_id": str(purchase_order_id), "action": "catalog-lines"}

    def execute() -> tuple[int, ProvisionReceiptCatalogResponse]:
        result = handler.handle_for_purchase_order(context=context, purchase_order_id=purchase_order_id)
        body = ProvisionReceiptCatalogResponse(
            products_created=result.products_created,
            items_created=result.items_created,
            products_reused=result.products_reused,
            items_reused=result.items_reused,
            lines_registered=result.lines_registered,
            registered_names=list(result.names.registered),
            created_product_names=list(result.names.created_products),
            reused_product_names=list(result.names.reused_products),
        )
        return status.HTTP_200_OK, body

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/purchase-orders/{purchase_order_id}/confirm",
    response_model=PurchaseOrderDetailResponse,
)
def confirm_purchase_order(
    purchase_order_id: UUID,
    body: ConfirmPurchaseOrderRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ConfirmPurchaseOrderHandler, Depends(get_confirm_purchase_order_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseOrderDetailResponse | JSONResponse:
    """Confirm a purchase order (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "purchase_order_id": str(purchase_order_id)}

    def execute() -> tuple[int, PurchaseOrderDetailResponse]:
        result = handler.handle(
            context=context,
            command=ConfirmPurchaseOrderCommand(
                purchase_order_id=purchase_order_id,
                confirmed_at=body.confirmed_at,
            ),
        )
        return status.HTTP_200_OK, _po_detail_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/purchase-orders/{purchase_order_id}/lines/{line_id}/cancel",
    response_model=PurchaseOrderDetailResponse,
)
def cancel_purchase_order_line(  # pylint: disable=too-many-positional-arguments
    purchase_order_id: UUID,
    line_id: UUID,
    body: CancelPurchaseOrderLineRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        CancelPurchaseOrderLineHandler,
        Depends(get_cancel_purchase_order_line_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseOrderDetailResponse | JSONResponse:
    """Cancel one purchase order line (Idempotency-Key required)."""
    payload = {
        **body.model_dump(mode="json"),
        "purchase_order_id": str(purchase_order_id),
        "line_id": str(line_id),
    }

    def execute() -> tuple[int, PurchaseOrderDetailResponse]:
        result = handler.handle(
            context=context,
            command=CancelPurchaseOrderLineCommand(
                purchase_order_id=purchase_order_id,
                line_id=line_id,
                cancelled_at=resolve_event_time(body.cancelled_at),
            ),
        )
        return status.HTTP_200_OK, _po_detail_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/purchase-orders/{purchase_order_id}/cancel",
    response_model=PurchaseOrderDetailResponse,
)
def cancel_purchase_order(
    purchase_order_id: UUID,
    body: CancelPurchaseOrderRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CancelPurchaseOrderHandler, Depends(get_cancel_purchase_order_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseOrderDetailResponse | JSONResponse:
    """Cancel a purchase order (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "purchase_order_id": str(purchase_order_id)}

    def execute() -> tuple[int, PurchaseOrderDetailResponse]:
        result = handler.handle(
            context=context,
            command=CancelPurchaseOrderCommand(
                purchase_order_id=purchase_order_id,
                cancelled_at=resolve_event_time(body.cancelled_at),
            ),
        )
        return status.HTTP_200_OK, _po_detail_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/receive-line",
    response_model=ReceivePurchaseOrderLineResponse,
    status_code=status.HTTP_201_CREATED,
)
def receive_purchase_order_line(
    body: ReceivePurchaseOrderLineRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ReceivePurchaseOrderLineHandler,
        Depends(get_receive_purchase_order_line_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ReceivePurchaseOrderLineResponse | JSONResponse:
    """Receive a PO line into a lot + ledger entry (site-scoped ledger write)."""

    def execute() -> tuple[int, ReceivePurchaseOrderLineResponse]:
        result = handler.handle(
            tenant_id=context.tenant_id,
            context=context,
            command=ReceivePurchaseOrderLineCommand(
                purchase_order_line_id=body.purchase_order_line_id,
                bin_id=body.bin_id,
                valuation=ReceiptValuation(
                    quantity=body.quantity,
                    qty_uom=body.qty_uom,
                    unit_cost=body.unit_cost,
                    currency=body.currency,
                ),
                lot_code=body.lot_code,
                received_at=body.received_at,
                expiry_date=body.expiry_date,
                actor_user_id=context.user_id,
            ),
        )
        response = ReceivePurchaseOrderLineResponse(
            inventory_lot_id=result.inventory_lot_id,
            purchase_order_line_receipt_id=result.purchase_order_line_receipt_id,
            input_transaction_id=result.input_transaction_id,
        )
        return status.HTTP_201_CREATED, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
