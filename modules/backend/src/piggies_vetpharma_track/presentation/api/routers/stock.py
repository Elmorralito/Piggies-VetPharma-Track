"""Derived stock and bin-content HTTP routes (FR-4.4)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from piggies_vetpharma_track.application.use_cases.query_stock import (
    QueryBinContentsCommand,
    QueryStockHandler,
    QueryStockOnHandCommand,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import get_auth_context, get_query_stock_handler
from piggies_vetpharma_track.presentation.api.schemas.stock import (
    BinContentLineResponse,
    BinContentsResponse,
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
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[QueryStockHandler, Depends(get_query_stock_handler)],
    as_of: Annotated[datetime | None, Query()] = None,
) -> BinContentsResponse:
    """Return current positive on-hand lines for a bin."""
    result = handler.bin_contents(
        tenant_id=context.tenant_id,
        command=QueryBinContentsCommand(bin_id=bin_id, as_of=as_of),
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
    )
