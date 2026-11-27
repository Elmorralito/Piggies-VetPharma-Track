"""Derived stock, bin-content, and consume HTTP routes (FR-4.4 / FR-8.x)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.inventory_consumer import DoseLimitApproachingEvent
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    BulkConsumeInventoryCommand,
    BulkConsumeInventoryLineCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.query_stock import (
    BIN_STOCK_READ_PERMISSIONS,
    QueryBinContentsCommand,
    QueryConsumptionCommand,
    QueryStockHandler,
    QueryStockOnHandCommand,
)
from piggies_vetpharma_track.application.use_cases.search_inventory_items import (
    SearchInventoryItemsCommand,
    SearchInventoryItemsHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.infrastructure.persistence.lot_locks import lot_ledger_balances
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_authorize_site_scoped_action_handler,
    get_consume_inventory_handler,
    get_idempotency_gate,
    get_query_stock_handler,
    get_search_inventory_items_handler,
    get_tenant_db_session,
    require_consume_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time
from piggies_vetpharma_track.presentation.api.schemas.stock import (
    BinContentLineResponse,
    BinContentsResponse,
    BinLotOnHandResponse,
    BinLotsResponse,
    ConsumeInventoryLegResponse,
    ConsumeInventoryLineResultResponse,
    ConsumeInventoryRequestBody,
    ConsumeInventoryResponse,
    ConsumptionResponse,
    DoseLimitApproachingResponse,
    InventoryItemSearchHitResponse,
    InventoryItemSearchResponse,
    StockOnHandResponse,
)

router = APIRouter(prefix="/v1/stock", tags=["stock"])


@router.get("/search", response_model=InventoryItemSearchResponse)
def search_inventory_items(
    *,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        SearchInventoryItemsHandler,
        Depends(get_search_inventory_items_handler),
    ],
    bin_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> InventoryItemSearchResponse:
    """Search catalog rows by code, name, class, supplier, product, ingredient, or lot."""
    hits = handler.handle(
        context,
        SearchInventoryItemsCommand(q=q, bin_id=bin_id, limit=limit),
    )
    return InventoryItemSearchResponse(
        q=q.strip(),
        bin_id=bin_id,
        limit=limit,
        items=[
            InventoryItemSearchHitResponse(
                item_id=hit.item_id,
                item_code=hit.item_code,
                item_name=hit.item_name,
                item_class=hit.item_class,
                base_uom=hit.base_uom,
                supplier_sku=hit.supplier_sku,
                supplier_code=hit.supplier_code,
                supplier_name=hit.supplier_name,
                product_code=hit.product_code,
                product_name=hit.product_name,
                active_ingredient=hit.active_ingredient,
                quantity_on_hand=hit.quantity_on_hand,
                quantity_uom=hit.quantity_uom,
                matched_lot_code=hit.matched_lot_code,
            )
            for hit in hits
        ],
    )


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
        context=context,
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
        context=context,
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


@router.get("/consumption", response_model=ConsumptionResponse)
def get_consumption(
    item_id: Annotated[UUID, Query()],
    bin_id: Annotated[UUID, Query()],
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[QueryStockHandler, Depends(get_query_stock_handler)],
    days: Annotated[int, Query(ge=1, le=365)] = 90,
) -> ConsumptionResponse:
    """Return absolute consumption and ADD over the last ``days`` from ledger facts."""
    result = handler.consumption(
        tenant_id=context.tenant_id,
        command=QueryConsumptionCommand(item_id=item_id, bin_id=bin_id, days=days),
        context=context,
    )
    return ConsumptionResponse(
        item_id=item_id,
        bin_id=bin_id,
        days=result.days,
        quantity=result.quantity,
        quantity_uom=result.quantity_uom,
        average_daily_demand=result.average_daily_demand,
        duration_ms=result.duration_ms,
        p95_ms=handler.latency_p95_ms(query_name="consumption"),
    )


@router.get("/bins/{bin_id}/lots", response_model=BinLotsResponse)
def get_bin_lots(
    bin_id: UUID,
    item_id: Annotated[UUID, Query()],
    *,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    authorizer: Annotated[
        AuthorizeSiteScopedActionHandler,
        Depends(get_authorize_site_scoped_action_handler),
    ],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> BinLotsResponse:
    """List purchased lots with positive on-hand for an item in a bin."""
    authorizer.assert_any_permission(
        context,
        AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=bin_id)),
        BIN_STOCK_READ_PERMISSIONS,
    )
    lots = list(
        session.execute(
            select(InventoryLot)
            .where(
                InventoryLot.tenant_id == context.tenant_id,
                InventoryLot.bin_id == bin_id,
                InventoryLot.item_id == item_id,
            )
            .order_by(
                InventoryLot.expiry_date.asc().nulls_last(),
                InventoryLot.received_at.asc(),
                InventoryLot.id.asc(),
            )
        )
        .scalars()
        .all()
    )
    balances = lot_ledger_balances(
        session,
        tenant_id=context.tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_ids=[lot.id for lot in lots],
    )
    return BinLotsResponse(
        bin_id=bin_id,
        item_id=item_id,
        lots=[
            BinLotOnHandResponse(
                lot_id=lot.id,
                item_id=lot.item_id,
                lot_code=lot.lot_code,
                quantity_on_hand=balances.get(lot.id, Decimal("0")),
                expiry_date=lot.expiry_date,
                received_at=lot.received_at,
            )
            for lot in lots
            if balances.get(lot.id, Decimal("0")) > 0
        ],
    )


@router.post(
    "/consume",
    response_model=ConsumeInventoryResponse,
    dependencies=[Depends(require_consume_module)],
)
def consume_inventory(
    body: ConsumeInventoryRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ConsumeInventoryHandler, Depends(get_consume_inventory_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ConsumeInventoryResponse | JSONResponse:
    """Consume one or more items from a bin (all-or-nothing bulk)."""

    def _dose_warning(
        event: DoseLimitApproachingEvent | None,
    ) -> DoseLimitApproachingResponse | None:
        if event is None:
            return None
        return DoseLimitApproachingResponse(
            alert_id=event.alert_id,
            vfd_id=event.vfd_id,
            consumed_dose=event.consumed_dose,
            dose_limit=event.dose_limit,
            threshold_ratio_bps=event.threshold_ratio_bps,
            correlation_id=event.correlation_id,
        )

    def execute() -> tuple[int, ConsumeInventoryResponse]:
        lines = body.resolved_lines()
        result = handler.handle_bulk(
            context=context,
            command=BulkConsumeInventoryCommand(
                bin_id=body.bin_id,
                occurred_at=resolve_event_time(body.occurred_at),
                actor_user_id=context.user_id,
                lines=tuple(
                    BulkConsumeInventoryLineCommand(
                        item_id=line.item_id,
                        quantity=line.quantity,
                        quantity_uom=line.quantity_uom,
                        vfd_id=line.vfd_id,
                        lot_id=line.lot_id,
                        correlation_id=line.correlation_id,
                    )
                    for line in lines
                ),
            ),
        )
        line_results = [
            ConsumeInventoryLineResultResponse(
                item_id=line.item_id,
                legs=[
                    ConsumeInventoryLegResponse(
                        lot_id=leg.lot_id,
                        input_transaction_id=leg.input_transaction_id,
                        quantity=leg.quantity,
                    )
                    for leg in line.legs
                ],
                vfd_id=line.vfd_id,
                dose_warning=_dose_warning(line.dose_warning),
            )
            for line in result.lines
        ]
        first = line_results[0] if line_results else None
        response = ConsumeInventoryResponse(
            legs=[
                ConsumeInventoryLegResponse(
                    lot_id=leg.lot_id,
                    input_transaction_id=leg.input_transaction_id,
                    quantity=leg.quantity,
                )
                for leg in result.legs
            ],
            line_results=line_results,
            vfd_id=first.vfd_id if first is not None else None,
            dose_warning=first.dose_warning if first is not None else None,
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
