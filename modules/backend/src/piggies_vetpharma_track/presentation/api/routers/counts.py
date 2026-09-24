"""Physical inventory count HTTP routes (FR-6.1–6.4)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.inventory_count import InventoryCountSnapshot
from piggies_vetpharma_track.application.use_cases.adjust_inventory_count_line import (
    AdjustInventoryCountLineCommand,
    AdjustInventoryCountLineHandler,
)
from piggies_vetpharma_track.application.use_cases.close_inventory_count import (
    CloseInventoryCountCommand,
    CloseInventoryCountHandler,
)
from piggies_vetpharma_track.application.use_cases.complete_inventory_count import (
    CompleteInventoryCountCommand,
    CompleteInventoryCountHandler,
    CompleteInventoryCountLine,
)
from piggies_vetpharma_track.application.use_cases.list_collection_reads import (
    GetCountCommand,
    GetCountHandler,
    ListCountsCommand,
    ListCountsHandler,
)
from piggies_vetpharma_track.application.use_cases.list_count_approvers import (
    ListCountApproversCommand,
    ListCountApproversHandler,
)
from piggies_vetpharma_track.application.use_cases.list_count_reliability import (
    ListBinsDueForCountCommand,
    ListBinsDueForCountHandler,
    ListUnadjustedVariancesCommand,
    ListUnadjustedVariancesHandler,
)
from piggies_vetpharma_track.application.use_cases.open_inventory_count import (
    OpenInventoryCountCommand,
    OpenInventoryCountHandler,
)
from piggies_vetpharma_track.application.use_cases.upsert_inventory_count_line import (
    UpsertInventoryCountLineCommand,
    UpsertInventoryCountLineHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_adjust_inventory_count_line_handler,
    get_auth_context,
    get_close_inventory_count_handler,
    get_complete_inventory_count_handler,
    get_get_count_handler,
    get_idempotency_gate,
    get_list_bins_due_for_count_handler,
    get_list_count_approvers_handler,
    get_list_counts_handler,
    get_list_unadjusted_variances_handler,
    get_open_inventory_count_handler,
    get_upsert_inventory_count_line_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.counts import (
    AdjustInventoryCountLineRequestBody,
    AdjustInventoryCountLineResponse,
    BinDueForCountListResponse,
    BinDueForCountResponse,
    CloseInventoryCountRequestBody,
    CompleteInventoryCountRequestBody,
    CompleteInventoryCountResponse,
    CountApproverCandidateResponse,
    CountApproverListResponse,
    CountLineResponse,
    InventoryCountListResponse,
    InventoryCountResponse,
    OpenInventoryCountRequestBody,
    UnadjustedVarianceExceptionListResponse,
    UnadjustedVarianceExceptionResponse,
    UpsertInventoryCountLineRequestBody,
)
from piggies_vetpharma_track.presentation.api.schemas.optional_datetime import resolve_event_time

router = APIRouter(prefix="/v1/counts", tags=["counts"])


def _to_count_response(snapshot: InventoryCountSnapshot) -> InventoryCountResponse:
    return InventoryCountResponse(
        count_id=snapshot.count_id,
        bin_id=snapshot.bin_id,
        status=snapshot.status,
        opened_at=snapshot.opened_at,
        closed_at=snapshot.closed_at,
        lines=[
            CountLineResponse(
                line_id=line.line_id,
                item_id=line.item_id,
                counted_qty=line.counted_qty,
                expected_qty=line.expected_qty,
                quantity_uom=line.quantity_uom,
                variance=line.variance,
                adjustment_transaction_id=line.adjustment_transaction_id,
            )
            for line in snapshot.lines
        ],
    )


@router.get("", response_model=InventoryCountListResponse)
def list_counts(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListCountsHandler, Depends(get_list_counts_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> InventoryCountListResponse:
    """List inventory counts, cursor-paginated, optionally filtered by status."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListCountsCommand(limit=limit, cursor=cursor, status=status_filter),
    )
    return InventoryCountListResponse(
        items=[_to_count_response(item) for item in result.items],
        next_cursor=result.next_cursor,
        limit=limit,
    )


@router.get(
    "/exceptions",
    response_model=UnadjustedVarianceExceptionListResponse,
)
def list_unadjusted_variances(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListUnadjustedVariancesHandler,
        Depends(get_list_unadjusted_variances_handler),
    ],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> UnadjustedVarianceExceptionListResponse:
    """Closed count lines with non-zero variance and no adjustment yet."""
    items = handler.handle(
        tenant_id=context.tenant_id,
        command=ListUnadjustedVariancesCommand(limit=limit),
    )
    return UnadjustedVarianceExceptionListResponse(
        items=[
            UnadjustedVarianceExceptionResponse(
                count_id=row.count_id,
                line_id=row.line_id,
                bin_id=row.bin_id,
                item_id=row.item_id,
                counted_qty=row.counted_qty,
                expected_qty=row.expected_qty,
                variance=row.variance,
                quantity_uom=row.quantity_uom,
                closed_at=row.closed_at,
            )
            for row in items
        ],
        limit=limit,
    )


@router.get("/due", response_model=BinDueForCountListResponse)
def list_bins_due_for_count(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListBinsDueForCountHandler,
        Depends(get_list_bins_due_for_count_handler),
    ],
    stale_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> BinDueForCountListResponse:
    """Bins whose last closed count is older than the stale window (tenant default)."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListBinsDueForCountCommand(stale_days=stale_days, limit=limit),
    )
    return BinDueForCountListResponse(
        items=[
            BinDueForCountResponse(
                bin_id=row.bin_id,
                last_closed_at=row.last_closed_at,
                days_since_last_count=row.days_since_last_count,
            )
            for row in result.items
        ],
        stale_days=result.stale_days,
        limit=limit,
    )


@router.get("/approvers", response_model=CountApproverListResponse)
def list_count_approvers(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ListCountApproversHandler, Depends(get_list_count_approvers_handler)],
    bin_id: Annotated[UUID, Query()],
) -> CountApproverListResponse:
    """List site approvers for the bin (count adjust picker)."""
    items = handler.handle(
        context=context,
        command=ListCountApproversCommand(bin_id=bin_id),
    )
    return CountApproverListResponse(
        items=[
            CountApproverCandidateResponse(
                user_id=row.user_id,
                email=row.email,
                display_name=row.display_name,
            )
            for row in items
        ],
    )


@router.post(
    "/complete",
    response_model=CompleteInventoryCountResponse,
    status_code=status.HTTP_201_CREATED,
)
def complete_inventory_count(
    body: CompleteInventoryCountRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        CompleteInventoryCountHandler,
        Depends(get_complete_inventory_count_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> CompleteInventoryCountResponse | JSONResponse:
    """Open, upsert lines, close, and auto-adjust non-zero variance per policy."""

    def execute() -> tuple[int, CompleteInventoryCountResponse]:
        result = handler.handle(
            context=context,
            command=CompleteInventoryCountCommand(
                bin_id=body.bin_id,
                lines=tuple(
                    CompleteInventoryCountLine(
                        item_id=line.item_id,
                        counted_qty=line.counted_qty,
                        quantity_uom=line.quantity_uom,
                    )
                    for line in body.lines
                ),
                occurred_at=resolve_event_time(body.occurred_at),
                actor_user_id=context.user_id,
                reason_code=body.reason_code,
                approved_by_user_id=body.approved_by_user_id,
            ),
        )
        response = CompleteInventoryCountResponse(
            count=_to_count_response(result.count),
            adjusted=result.adjusted,
            adjustment_transaction_id=result.adjustment_transaction_id,
            within_tolerance=result.within_tolerance,
            needs_approver=result.needs_approver,
        )
        return status.HTTP_201_CREATED, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get("/{count_id}", response_model=InventoryCountResponse)
def get_count(
    count_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetCountHandler, Depends(get_get_count_handler)],
) -> InventoryCountResponse:
    """Get an inventory count with its lines."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetCountCommand(count_id=count_id),
    )
    return _to_count_response(result)


@router.post("", response_model=InventoryCountResponse, status_code=status.HTTP_201_CREATED)
def open_inventory_count(
    body: OpenInventoryCountRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[OpenInventoryCountHandler, Depends(get_open_inventory_count_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> InventoryCountResponse | JSONResponse:
    """Open a physical count at a bin (no expected_qty yet)."""

    def execute() -> tuple[int, InventoryCountResponse]:
        result = handler.handle(
            context=context,
            command=OpenInventoryCountCommand(
                bin_id=body.bin_id,
                opened_at=resolve_event_time(body.opened_at),
                actor_user_id=context.user_id,
            ),
        )
        return status.HTTP_201_CREATED, _to_count_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.put("/{count_id}/lines", response_model=InventoryCountResponse)
def upsert_inventory_count_line(
    count_id: UUID,
    body: UpsertInventoryCountLineRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        UpsertInventoryCountLineHandler,
        Depends(get_upsert_inventory_count_line_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> InventoryCountResponse | JSONResponse:
    """Record or replace counted quantity for an item on an open count."""
    payload = {**body.model_dump(mode="json"), "count_id": str(count_id)}

    def execute() -> tuple[int, InventoryCountResponse]:
        result = handler.handle(
            context=context,
            command=UpsertInventoryCountLineCommand(
                count_id=count_id,
                item_id=body.item_id,
                counted_qty=body.counted_qty,
                quantity_uom=body.quantity_uom,
            ),
        )
        return status.HTTP_200_OK, _to_count_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post("/{count_id}/close", response_model=InventoryCountResponse)
def close_inventory_count(
    count_id: UUID,
    body: CloseInventoryCountRequestBody,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CloseInventoryCountHandler, Depends(get_close_inventory_count_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> InventoryCountResponse | JSONResponse:
    """Snapshot expected ledger quantities and lock the count."""
    payload = {**body.model_dump(mode="json"), "count_id": str(count_id)}

    def execute() -> tuple[int, InventoryCountResponse]:
        result = handler.handle(
            context=context,
            command=CloseInventoryCountCommand(
                count_id=count_id,
                closed_at=resolve_event_time(body.closed_at),
                closed_by_user_id=context.user_id,
            ),
        )
        return status.HTTP_200_OK, _to_count_response(result)

    return gate.run(payload=payload, execute=execute)


@router.post(
    "/{count_id}/lines/{line_id}/adjust",
    response_model=AdjustInventoryCountLineResponse,
)
def adjust_inventory_count_line(
    count_id: UUID,
    line_id: UUID,
    body: AdjustInventoryCountLineRequestBody,
    *,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        AdjustInventoryCountLineHandler,
        Depends(get_adjust_inventory_count_line_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> AdjustInventoryCountLineResponse | JSONResponse:
    """Post a non-zero variance adjustment with FR-6.4 audit fields."""
    payload = {
        **body.model_dump(mode="json"),
        "count_id": str(count_id),
        "line_id": str(line_id),
    }

    def execute() -> tuple[int, AdjustInventoryCountLineResponse]:
        result = handler.handle(
            context=context,
            command=AdjustInventoryCountLineCommand(
                count_id=count_id,
                line_id=line_id,
                reason_code=body.reason_code,
                approved_by_user_id=body.approved_by_user_id,
                actor_user_id=context.user_id,
                occurred_at=resolve_event_time(body.occurred_at),
                corrects_transaction_id=body.corrects_transaction_id,
            ),
        )
        response = AdjustInventoryCountLineResponse(
            count=_to_count_response(result.count),
            transaction_id=result.transaction_id,
            variance=result.variance,
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=payload, execute=execute)
