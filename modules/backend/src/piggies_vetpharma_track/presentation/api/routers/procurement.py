"""Purchase-order receiving HTTP routes (FR-3.2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import ReceiptValuation
from piggies_vetpharma_track.application.use_cases.receive_purchase_order_line import (
    ReceivePurchaseOrderLineCommand,
    ReceivePurchaseOrderLineHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_idempotency_gate,
    get_receive_purchase_order_line_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.procurement import (
    ReceivePurchaseOrderLineRequestBody,
    ReceivePurchaseOrderLineResponse,
)

router = APIRouter(prefix="/v1/procurement", tags=["procurement"])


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
