"""Purchase-order and supplier HTTP routes (FR-3.1 / FR-3.2 / FR-3.3)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.procurement import PurchaseOrderDetail
from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import ReceiptValuation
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
from piggies_vetpharma_track.application.use_cases.receive_purchase_order_line import (
    ReceivePurchaseOrderLineCommand,
    ReceivePurchaseOrderLineHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_cancel_purchase_order_handler,
    get_cancel_purchase_order_line_handler,
    get_confirm_purchase_order_handler,
    get_create_purchase_order_handler,
    get_create_supplier_handler,
    get_get_purchase_order_handler,
    get_idempotency_gate,
    get_list_purchase_orders_handler,
    get_list_suppliers_handler,
    get_receive_purchase_order_line_handler,
    get_update_draft_purchase_order_handler,
    get_update_supplier_handler,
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
    PurchaseOrderLineResponse,
    PurchaseOrderListResponse,
    PurchaseOrderSummaryResponse,
    SupplierListResponse,
    SupplierResponse,
    UpdatePurchaseOrderRequestBody,
    UpdateSupplierRequestBody,
)

router = APIRouter(prefix="/v1/procurement", tags=["procurement"])


def _po_detail_response(detail: PurchaseOrderDetail) -> PurchaseOrderDetailResponse:
    return PurchaseOrderDetailResponse(
        id=detail.id,
        supplier_id=detail.supplier_id,
        destination_site_id=detail.destination_site_id,
        po_number=detail.po_number,
        confirmed_at=detail.confirmed_at,
        status=detail.status,
        lines=[
            PurchaseOrderLineResponse(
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
            )
            for line in detail.lines
        ],
        supplier_invoice_ref=detail.supplier_invoice_ref,
        cancelled_at=detail.cancelled_at,
        purchase_request_id=detail.purchase_request_id,
    )


@router.get("/suppliers", response_model=SupplierListResponse)
def list_suppliers(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListSuppliersHandler, Depends(get_list_suppliers_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
) -> SupplierListResponse:
    """List suppliers, cursor-paginated."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListSuppliersCommand(limit=limit, cursor=cursor),
    )
    return SupplierListResponse(
        items=[
            SupplierResponse(
                id=item.id,
                code=item.code,
                name=item.name,
                is_active=item.is_active,
            )
            for item in result.items
        ],
        next_cursor=result.next_cursor,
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
            command=CreateSupplierCommand(code=body.code, name=body.name),
        )
        return status.HTTP_201_CREATED, SupplierResponse(
            id=result.id,
            code=result.code,
            name=result.name,
            is_active=result.is_active,
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/suppliers/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: UUID,
    body: UpdateSupplierRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateSupplierHandler, Depends(get_update_supplier_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SupplierResponse | JSONResponse:
    """Update a supplier's name or active flag (Idempotency-Key required)."""
    payload = {**body.model_dump(mode="json"), "supplier_id": str(supplier_id)}

    def execute() -> tuple[int, SupplierResponse]:
        result = handler.handle(
            context=context,
            command=UpdateSupplierCommand(
                supplier_id=supplier_id,
                name=body.name,
                is_active=body.is_active,
            ),
        )
        return status.HTTP_200_OK, SupplierResponse(
            id=result.id,
            code=result.code,
            name=result.name,
            is_active=result.is_active,
        )

    return gate.run(payload=payload, execute=execute)


@router.get("/purchase-orders", response_model=PurchaseOrderListResponse)
def list_purchase_orders(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListPurchaseOrdersHandler, Depends(get_list_purchase_orders_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
) -> PurchaseOrderListResponse:
    """List purchase order summaries, cursor-paginated."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListPurchaseOrdersCommand(limit=limit, cursor=cursor),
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
) -> PurchaseOrderDetailResponse:
    """Get a purchase order with its lines."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetPurchaseOrderCommand(purchase_order_id=purchase_order_id),
    )
    return _po_detail_response(result)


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
            ),
        )
        return status.HTTP_200_OK, _po_detail_response(result)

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
                confirmed_at=resolve_event_time(body.confirmed_at),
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
                received_at=resolve_event_time(body.received_at),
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
