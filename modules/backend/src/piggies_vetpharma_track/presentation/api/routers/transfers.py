"""Stock-transfer HTTP routes (FR-5.1 / FR-5.2 / FR-5.3)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.stock_transfer import (
    StockTransferSnapshot,
    TransferQuantity,
    TransferRoute,
)
from piggies_vetpharma_track.application.use_cases.cancel_stock_transfer import (
    CancelStockTransferCommand,
    CancelStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.complete_stock_transfer import (
    CompleteStockTransferCommand,
    CompleteStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.initiate_stock_transfer import (
    InitiateStockTransferCommand,
    InitiateStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.list_collection_reads import (
    GetTransferCommand,
    GetTransferHandler,
    ListTransfersCommand,
    ListTransfersHandler,
)
from piggies_vetpharma_track.application.use_cases.update_stock_transfer import (
    UpdateStockTransferCommand,
    UpdateStockTransferHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_cancel_stock_transfer_handler,
    get_complete_stock_transfer_handler,
    get_get_transfer_handler,
    get_idempotency_gate,
    get_initiate_stock_transfer_handler,
    get_list_transfers_handler,
    get_update_stock_transfer_handler,
    require_transfers_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time
from piggies_vetpharma_track.presentation.api.schemas.transfers import (
    CancelStockTransferRequestBody,
    CompleteStockTransferRequestBody,
    InitiateStockTransferRequestBody,
    StockTransferListResponse,
    StockTransferResponse,
    UpdateStockTransferRequestBody,
)

router = APIRouter(
    prefix="/v1/transfers",
    tags=["transfers"],
    dependencies=[Depends(require_transfers_module)],
)


def _to_response(snapshot: StockTransferSnapshot) -> StockTransferResponse:
    return StockTransferResponse(
        transfer_id=snapshot.transfer_id,
        status=snapshot.status,
        item_id=snapshot.route.item_id,
        lot_id=snapshot.route.lot_id,
        source_bin_id=snapshot.route.source_bin_id,
        destination_bin_id=snapshot.route.destination_bin_id,
        quantity=snapshot.route.amount.quantity,
        quantity_uom=snapshot.route.amount.quantity_uom,
        entered_quantity=snapshot.route.amount.entered_quantity,
        entered_uom=snapshot.route.amount.entered_uom,
        conversion_factor=snapshot.route.amount.conversion_factor,
        destination_lot_id=snapshot.destination_lot_id,
        outbound_transaction_id=snapshot.legs.outbound_transaction_id,
        inbound_transaction_id=snapshot.legs.inbound_transaction_id,
        initiated_at=snapshot.times.initiated_at,
        completed_at=snapshot.times.completed_at,
        cancelled_at=snapshot.times.cancelled_at,
    )


@router.get("", response_model=StockTransferListResponse)
def list_transfers(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListTransfersHandler, Depends(get_list_transfers_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> StockTransferListResponse:
    """List stock transfers, cursor-paginated, optionally filtered by status."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListTransfersCommand(limit=limit, cursor=cursor, status=status_filter),
    )
    return StockTransferListResponse(
        items=[_to_response(item) for item in result.items],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.get("/{transfer_id}", response_model=StockTransferResponse)
def get_transfer(
    transfer_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetTransferHandler, Depends(get_get_transfer_handler)],
) -> StockTransferResponse:
    """Get a stock transfer."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetTransferCommand(transfer_id=transfer_id),
    )
    return _to_response(result)


@router.post("", response_model=StockTransferResponse, status_code=status.HTTP_201_CREATED)
def initiate_stock_transfer(
    body: InitiateStockTransferRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[InitiateStockTransferHandler, Depends(get_initiate_stock_transfer_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> StockTransferResponse | JSONResponse:
    """Open an initiated transfer header (no ledger legs yet)."""

    def execute() -> tuple[int, StockTransferResponse]:
        result = handler.handle(
            context=context,
            command=InitiateStockTransferCommand(
                route=TransferRoute(
                    item_id=body.item_id,
                    lot_id=body.lot_id,
                    source_bin_id=body.source_bin_id,
                    destination_bin_id=body.destination_bin_id,
                    amount=TransferQuantity(
                        quantity=body.quantity,
                        quantity_uom=body.quantity_uom,
                    ),
                ),
                initiated_at=resolve_event_time(body.initiated_at),
                actor_user_id=context.user_id,
            ),
        )
        return status.HTTP_201_CREATED, _to_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/{transfer_id}", response_model=StockTransferResponse)
def update_stock_transfer(
    transfer_id: UUID,
    body: UpdateStockTransferRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateStockTransferHandler, Depends(get_update_stock_transfer_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> StockTransferResponse | JSONResponse:
    """Update destination and/or initiated_at while the transfer is initiated."""
    payload = {**body.model_dump(mode="json"), "transfer_id": str(transfer_id)}

    def execute() -> tuple[int, StockTransferResponse]:
        result = handler.handle(
            context=context,
            command=UpdateStockTransferCommand(
                transfer_id=transfer_id,
                destination_bin_id=body.destination_bin_id,
                initiated_at=body.initiated_at,
            ),
        )
        return status.HTTP_200_OK, _to_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post("/{transfer_id}/complete", response_model=StockTransferResponse)
def complete_stock_transfer(
    transfer_id: UUID,
    body: CompleteStockTransferRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CompleteStockTransferHandler, Depends(get_complete_stock_transfer_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> StockTransferResponse | JSONResponse:
    """Commit both ledger legs and flip status to completed in one Unit of Work."""
    payload = {**body.model_dump(mode="json"), "transfer_id": str(transfer_id)}

    def execute() -> tuple[int, StockTransferResponse]:
        result = handler.handle(
            context=context,
            command=CompleteStockTransferCommand(
                transfer_id=transfer_id,
                completed_at=resolve_event_time(body.completed_at),
                actor_user_id=context.user_id,
            ),
        )
        return status.HTTP_200_OK, _to_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post("/{transfer_id}/cancel", response_model=StockTransferResponse)
def cancel_stock_transfer(
    transfer_id: UUID,
    body: CancelStockTransferRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CancelStockTransferHandler, Depends(get_cancel_stock_transfer_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> StockTransferResponse | JSONResponse:
    """Cancel an initiated transfer; invalid transitions return 409."""
    payload = {**body.model_dump(mode="json"), "transfer_id": str(transfer_id)}

    def execute() -> tuple[int, StockTransferResponse]:
        result = handler.handle(
            context=context,
            command=CancelStockTransferCommand(
                transfer_id=transfer_id,
                cancelled_at=resolve_event_time(body.cancelled_at),
                actor_user_id=context.user_id,
            ),
        )
        return status.HTTP_200_OK, _to_response(result)

    return gate.run(payload=payload, execute=execute)
