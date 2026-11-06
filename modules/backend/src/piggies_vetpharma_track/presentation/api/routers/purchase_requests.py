"""Purchase-request HTTP routes (worker need → approve → convert to PO)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.purchase_request import PurchaseRequestSnapshot
from piggies_vetpharma_track.application.use_cases.manage_purchase_requests import (
    ApprovePurchaseRequestHandler,
    CancelPurchaseRequestCommand,
    CancelPurchaseRequestHandler,
    ConvertLinePricingCommand,
    ConvertPurchaseRequestCommand,
    ConvertPurchaseRequestHandler,
    CreatePurchaseRequestCommand,
    CreatePurchaseRequestHandler,
    DecidePurchaseRequestCommand,
    GetPurchaseRequestCommand,
    GetPurchaseRequestHandler,
    ListPurchaseRequestsCommand,
    ListPurchaseRequestsHandler,
    PurchaseRequestLineCommand,
    RejectPurchaseRequestHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_approve_purchase_request_handler,
    get_auth_context,
    get_cancel_purchase_request_handler,
    get_convert_purchase_request_handler,
    get_create_purchase_request_handler,
    get_get_purchase_request_handler,
    get_idempotency_gate,
    get_list_purchase_requests_handler,
    get_reject_purchase_request_handler,
    require_procurement_orders,
    require_procurement_requests,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time
from piggies_vetpharma_track.presentation.api.schemas.purchase_request import (
    CancelPurchaseRequestBody,
    ConvertPurchaseRequestBody,
    CreatePurchaseRequestBody,
    DecidePurchaseRequestBody,
    PurchaseRequestLineResponse,
    PurchaseRequestListResponse,
    PurchaseRequestResponse,
)

router = APIRouter(
    prefix="/v1/purchase-requests",
    tags=["purchase-requests"],
    dependencies=[Depends(require_procurement_requests)],
)


def _response(snapshot: PurchaseRequestSnapshot) -> PurchaseRequestResponse:
    return PurchaseRequestResponse(
        id=snapshot.id,
        destination_site_id=snapshot.destination_site_id,
        status=snapshot.status,
        version=snapshot.version,
        note=snapshot.note,
        requested_by_user_id=snapshot.requested_by_user_id,
        decided_at=snapshot.decided_at,
        decided_by_user_id=snapshot.decided_by_user_id,
        cancelled_at=snapshot.cancelled_at,
        cancelled_by_user_id=snapshot.cancelled_by_user_id,
        converted_at=snapshot.converted_at,
        converted_by_user_id=snapshot.converted_by_user_id,
        purchase_order_id=snapshot.purchase_order_id,
        created_at=snapshot.created_at,
        author_email=snapshot.author_email,
        author_display_name=snapshot.author_display_name,
        lines=[
            PurchaseRequestLineResponse(
                line_id=line.line_id,
                line_number=line.line_number,
                reference_product_id=line.reference_product_id,
                item_id=line.item_id,
                qty_requested=line.qty_requested,
                qty_uom=line.qty_uom,
            )
            for line in snapshot.lines
        ],
    )


@router.get("", response_model=PurchaseRequestListResponse)
def list_purchase_requests(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListPurchaseRequestsHandler, Depends(get_list_purchase_requests_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> PurchaseRequestListResponse:
    """List purchase requests, cursor-paginated, optionally filtered by status."""
    result = handler.handle(
        context=context,
        command=ListPurchaseRequestsCommand(limit=limit, cursor=cursor, status=status_filter),
    )
    return PurchaseRequestListResponse(
        items=[_response(item) for item in result.items],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.get("/{request_id}", response_model=PurchaseRequestResponse)
def get_purchase_request(
    request_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetPurchaseRequestHandler, Depends(get_get_purchase_request_handler)],
) -> PurchaseRequestResponse:
    """Get a purchase request with its lines."""
    return _response(
        handler.handle(
            context=context,
            command=GetPurchaseRequestCommand(request_id=request_id),
        )
    )


@router.post("", response_model=PurchaseRequestResponse, status_code=status.HTTP_201_CREATED)
def create_purchase_request(
    body: CreatePurchaseRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreatePurchaseRequestHandler, Depends(get_create_purchase_request_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseRequestResponse | JSONResponse:
    """Create a draft purchase request (Idempotency-Key required)."""

    def execute() -> tuple[int, PurchaseRequestResponse]:
        result = handler.handle(
            context=context,
            command=CreatePurchaseRequestCommand(
                destination_site_id=body.destination_site_id,
                note=body.note,
                lines=tuple(
                    PurchaseRequestLineCommand(
                        reference_product_id=line.reference_product_id,
                        line_number=line.line_number or (index + 1),
                        qty_requested=line.qty_requested,
                        qty_uom=line.qty_uom,
                    )
                    for index, line in enumerate(body.lines)
                ),
            ),
        )
        return status.HTTP_201_CREATED, _response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/{request_id}/approve", response_model=PurchaseRequestResponse)
def approve_purchase_request(
    request_id: UUID,
    body: DecidePurchaseRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ApprovePurchaseRequestHandler, Depends(get_approve_purchase_request_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseRequestResponse | JSONResponse:
    """Approve a purchase request at expected_version (Idempotency-Key required)."""

    def execute() -> tuple[int, PurchaseRequestResponse]:
        return status.HTTP_200_OK, _response(
            handler.handle(
                context=context,
                command=DecidePurchaseRequestCommand(
                    request_id=request_id,
                    expected_version=body.expected_version,
                    decided_at=resolve_event_time(body.decided_at),
                ),
            )
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/{request_id}/reject", response_model=PurchaseRequestResponse)
def reject_purchase_request(
    request_id: UUID,
    body: DecidePurchaseRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[RejectPurchaseRequestHandler, Depends(get_reject_purchase_request_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseRequestResponse | JSONResponse:
    """Reject a purchase request at expected_version (Idempotency-Key required)."""

    def execute() -> tuple[int, PurchaseRequestResponse]:
        return status.HTTP_200_OK, _response(
            handler.handle(
                context=context,
                command=DecidePurchaseRequestCommand(
                    request_id=request_id,
                    expected_version=body.expected_version,
                    decided_at=resolve_event_time(body.decided_at),
                ),
            )
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/{request_id}/cancel", response_model=PurchaseRequestResponse)
def cancel_purchase_request(
    request_id: UUID,
    body: CancelPurchaseRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CancelPurchaseRequestHandler, Depends(get_cancel_purchase_request_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseRequestResponse | JSONResponse:
    """Cancel a purchase request at expected_version (Idempotency-Key required)."""

    def execute() -> tuple[int, PurchaseRequestResponse]:
        return status.HTTP_200_OK, _response(
            handler.handle(
                context=context,
                command=CancelPurchaseRequestCommand(
                    request_id=request_id,
                    expected_version=body.expected_version,
                    cancelled_at=resolve_event_time(body.cancelled_at),
                ),
            )
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post(
    "/{request_id}/convert",
    response_model=PurchaseRequestResponse,
    dependencies=[Depends(require_procurement_orders)],
)
def convert_purchase_request(
    request_id: UUID,
    body: ConvertPurchaseRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ConvertPurchaseRequestHandler, Depends(get_convert_purchase_request_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PurchaseRequestResponse | JSONResponse:
    """Convert an approved purchase request into a purchase order (Idempotency-Key required)."""

    def execute() -> tuple[int, PurchaseRequestResponse]:
        return status.HTTP_200_OK, _response(
            handler.handle(
                context=context,
                command=ConvertPurchaseRequestCommand(
                    request_id=request_id,
                    expected_version=body.expected_version,
                    supplier_id=body.supplier_id,
                    po_number=body.po_number,
                    converted_at=resolve_event_time(body.converted_at),
                    supplier_invoice_ref=body.supplier_invoice_ref,
                    line_pricing=tuple(
                        ConvertLinePricingCommand(
                            line_number=line.line_number,
                            item_id=line.item_id,
                            unit_cost=line.unit_cost,
                            currency=line.currency,
                        )
                        for line in body.line_pricing
                    ),
                ),
            )
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
