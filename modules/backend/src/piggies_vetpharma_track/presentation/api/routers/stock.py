"""Derived stock, bin-content, and FEFO consume HTTP routes (FR-4.4 / FR-8.x)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    ConsumeInventoryCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.query_stock import (
    QueryBinContentsCommand,
    QueryStockHandler,
    QueryStockOnHandCommand,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_consume_inventory_handler,
    get_idempotency_gate,
    get_query_stock_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.stock import (
    BinContentLineResponse,
    BinContentsResponse,
    ConsumeInventoryLegResponse,
    ConsumeInventoryRequestBody,
    ConsumeInventoryResponse,
    DoseLimitApproachingResponse,
    StockOnHandResponse,
)

router = APIRouter(prefix="/v1/stock", tags=["stock"])


@router.get("/on-hand", response_model=StockOnHandResponse)
def get_stock_on_hand(
    item_id: Annotated[UUID, Query()],
    bin_id: Annotated[UUID, Query()],
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[QueryStockHandler, Depends(get_query_stock_handler)],
    as_of: Annotated[datetime | None, Query()] = None,
) -> StockOnHandResponse:
    """Return derived stock for one item at one bin from ledger facts."""
    result = handler.stock_on_hand(
        tenant_id=context.tenant_id,
        command=QueryStockOnHandCommand(item_id=item_id, bin_id=bin_id, as_of=as_of),
    )
    return StockOnHandResponse(
        item_id=item_id,
        bin_id=bin_id,
        quantity=result.quantity,
        quantity_uom=result.quantity_uom,
        as_of=as_of,
        duration_ms=result.duration_ms,
        p95_ms=handler.latency_p95_ms(query_name="stock_on_hand"),
    )


@router.get("/bins/{bin_id}/contents", response_model=BinContentsResponse)
def get_bin_contents(
    bin_id: UUID,
    *,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[QueryStockHandler, Depends(get_query_stock_handler)],
    as_of: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
) -> BinContentsResponse:
    """Return current positive on-hand lines for a bin (opaque cursor pages)."""
    result = handler.bin_contents(
        tenant_id=context.tenant_id,
        command=QueryBinContentsCommand(
            bin_id=bin_id,
            as_of=as_of,
            limit=limit,
            cursor=cursor,
        ),
    )
    return BinContentsResponse(
        bin_id=bin_id,
        lines=[
            BinContentLineResponse(
                item_id=line.item_id,
                quantity=line.quantity,
                quantity_uom=line.quantity_uom,
            )
            for line in result.lines
        ],
        as_of=as_of,
        duration_ms=result.duration_ms,
        p95_ms=handler.latency_p95_ms(query_name="bin_contents"),
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.post("/consume", response_model=ConsumeInventoryResponse)
def consume_inventory(
    body: ConsumeInventoryRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ConsumeInventoryHandler, Depends(get_consume_inventory_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ConsumeInventoryResponse | JSONResponse:
    """FEFO-consume stock; hard-block VFD-controlled items without authorization."""

    def execute() -> tuple[int, ConsumeInventoryResponse]:
        result = handler.handle(
            tenant_id=context.tenant_id,
            command=ConsumeInventoryCommand(
                item_id=body.item_id,
                bin_id=body.bin_id,
                quantity=body.quantity,
                quantity_uom=body.quantity_uom,
                occurred_at=body.occurred_at,
                actor_user_id=context.user_id,
                vfd_id=body.vfd_id,
                correlation_id=body.correlation_id,
            ),
        )
        dose_warning = None
        if result.dose_warning is not None:
            dose_warning = DoseLimitApproachingResponse(
                alert_id=result.dose_warning.alert_id,
                vfd_id=result.dose_warning.vfd_id,
                consumed_dose=result.dose_warning.consumed_dose,
                dose_limit=result.dose_warning.dose_limit,
                threshold_ratio_bps=result.dose_warning.threshold_ratio_bps,
                correlation_id=result.dose_warning.correlation_id,
            )
        response = ConsumeInventoryResponse(
            legs=[
                ConsumeInventoryLegResponse(
                    lot_id=leg.lot_id,
                    input_transaction_id=leg.input_transaction_id,
                    quantity=leg.quantity,
                )
                for leg in result.legs
            ],
            vfd_id=result.vfd_id,
            dose_warning=dose_warning,
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
