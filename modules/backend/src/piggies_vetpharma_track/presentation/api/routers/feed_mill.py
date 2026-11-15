"""Feed-mill ration and batch HTTP routes (FR-2.5 / FR-2.6)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.feed_mill import RationDetail
from piggies_vetpharma_track.application.use_cases.manage_feed_mill import (
    CreateFeedBatchCommand,
    CreateFeedBatchHandler,
    CreateRationCommand,
    CreateRationHandler,
    CreateRationLineCommand,
    GetRationCommand,
    GetRationHandler,
    ListFeedBatchesCommand,
    ListFeedBatchesHandler,
    ListRationsCommand,
    ListRationsHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_create_feed_batch_handler,
    get_create_ration_handler,
    get_get_ration_handler,
    get_idempotency_gate,
    get_list_feed_batches_handler,
    get_list_rations_handler,
    require_feed_mill_module,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.feed_mill import (
    CreateFeedBatchRequestBody,
    CreateRationRequestBody,
    FeedBatchListResponse,
    FeedBatchResponse,
    RationDetailResponse,
    RationLineResponse,
    RationListResponse,
    RationSummaryResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time

router = APIRouter(
    prefix="/v1/feed-mill",
    tags=["feed-mill"],
    dependencies=[Depends(require_feed_mill_module)],
)


def _ration_detail_response(detail: RationDetail) -> RationDetailResponse:
    return RationDetailResponse(
        id=detail.id,
        name=detail.name,
        version=detail.version,
        target_stage=detail.target_stage,
        lines=[
            RationLineResponse(
                line_id=line.line_id,
                item_id=line.item_id,
                pct_inclusion=line.pct_inclusion,
            )
            for line in detail.lines
        ],
    )


@router.get("/rations", response_model=RationListResponse)
def list_rations(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListRationsHandler, Depends(get_list_rations_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
) -> RationListResponse:
    """List feed mill rations, cursor-paginated."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListRationsCommand(limit=limit, cursor=cursor),
    )
    return RationListResponse(
        items=[
            RationSummaryResponse(
                id=item.id,
                name=item.name,
                version=item.version,
                target_stage=item.target_stage,
                lines=[
                    RationLineResponse(
                        line_id=line.line_id,
                        item_id=line.item_id,
                        pct_inclusion=line.pct_inclusion,
                    )
                    for line in item.lines
                ],
            )
            for item in result.items
        ],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.get("/rations/{ration_id}", response_model=RationDetailResponse)
def get_ration(
    ration_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetRationHandler, Depends(get_get_ration_handler)],
) -> RationDetailResponse:
    """Get a feed mill ration with its ingredient lines."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetRationCommand(ration_id=ration_id),
    )
    return _ration_detail_response(result)


@router.post("/rations", response_model=RationDetailResponse, status_code=status.HTTP_201_CREATED)
def create_ration(
    body: CreateRationRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateRationHandler, Depends(get_create_ration_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> RationDetailResponse | JSONResponse:
    """Create a feed mill ration with ingredient lines (Idempotency-Key required)."""

    def execute() -> tuple[int, RationDetailResponse]:
        result = handler.handle(
            context=context,
            command=CreateRationCommand(
                name=body.name,
                version=body.version,
                target_stage=body.target_stage,
                lines=tuple(
                    CreateRationLineCommand(
                        item_id=line.item_id,
                        pct_inclusion=line.pct_inclusion,
                    )
                    for line in body.lines
                ),
            ),
        )
        return status.HTTP_201_CREATED, _ration_detail_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get("/batches", response_model=FeedBatchListResponse)
def list_feed_batches(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListFeedBatchesHandler, Depends(get_list_feed_batches_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
) -> FeedBatchListResponse:
    """List feed batches, cursor-paginated."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListFeedBatchesCommand(limit=limit, cursor=cursor),
    )
    return FeedBatchListResponse(
        items=[
            FeedBatchResponse(
                id=item.id,
                ration_id=item.ration_id,
                lot_code=item.lot_code,
                quantity=item.quantity,
                quantity_uom=item.quantity_uom,
                produced_at=item.produced_at,
            )
            for item in result.items
        ],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.post("/batches", response_model=FeedBatchResponse, status_code=status.HTTP_201_CREATED)
def create_feed_batch(
    body: CreateFeedBatchRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateFeedBatchHandler, Depends(get_create_feed_batch_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> FeedBatchResponse | JSONResponse:
    """Record a feed batch produced from a ration (Idempotency-Key required)."""

    def execute() -> tuple[int, FeedBatchResponse]:
        result = handler.handle(
            context=context,
            command=CreateFeedBatchCommand(
                ration_id=body.ration_id,
                lot_code=body.lot_code,
                quantity=body.quantity,
                quantity_uom=body.quantity_uom,
                produced_at=resolve_event_time(body.produced_at),
            ),
        )
        return status.HTTP_201_CREATED, FeedBatchResponse(
            id=result.id,
            ration_id=result.ration_id,
            lot_code=result.lot_code,
            quantity=result.quantity,
            quantity_uom=result.quantity_uom,
            produced_at=result.produced_at,
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
