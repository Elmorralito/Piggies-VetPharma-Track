"""Stock-transfer HTTP routes (FR-5.1 / FR-5.2 / FR-5.3)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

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
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_cancel_stock_transfer_handler,
    get_complete_stock_transfer_handler,
    get_initiate_stock_transfer_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.transfers import (
    CancelStockTransferRequestBody,
    CompleteStockTransferRequestBody,
    InitiateStockTransferRequestBody,
    StockTransferResponse,
)

router = APIRouter(prefix="/v1/transfers", tags=["transfers"])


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
        outbound_transaction_id=snapshot.legs.outbound_transaction_id,
        inbound_transaction_id=snapshot.legs.inbound_transaction_id,
        initiated_at=snapshot.times.initiated_at,
        completed_at=snapshot.times.completed_at,
        cancelled_at=snapshot.times.cancelled_at,
    )


@router.post("", response_model=StockTransferResponse, status_code=status.HTTP_201_CREATED)
def initiate_stock_transfer(
    body: InitiateStockTransferRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[InitiateStockTransferHandler, Depends(get_initiate_stock_transfer_handler)],
) -> StockTransferResponse:
    """Open an initiated transfer header (no ledger legs yet)."""
    result = handler.handle(
        tenant_id=context.tenant_id,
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
            initiated_at=body.initiated_at,
            actor_user_id=context.user_id,
        ),
    )
    return _to_response(result)


@router.post("/{transfer_id}/complete", response_model=StockTransferResponse)
def complete_stock_transfer(
    transfer_id: UUID,
    body: CompleteStockTransferRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CompleteStockTransferHandler, Depends(get_complete_stock_transfer_handler)],
) -> StockTransferResponse:
    """Commit both ledger legs and flip status to completed in one Unit of Work."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=CompleteStockTransferCommand(
            transfer_id=transfer_id,
            completed_at=body.completed_at,
            actor_user_id=context.user_id,
        ),
    )
    return _to_response(result)


@router.post("/{transfer_id}/cancel", response_model=StockTransferResponse)
def cancel_stock_transfer(
    transfer_id: UUID,
    body: CancelStockTransferRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CancelStockTransferHandler, Depends(get_cancel_stock_transfer_handler)],
) -> StockTransferResponse:
    """Cancel an initiated transfer; invalid transitions return 409."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=CancelStockTransferCommand(
            transfer_id=transfer_id,
            cancelled_at=body.cancelled_at,
            actor_user_id=context.user_id,
        ),
    )
    return _to_response(result)
