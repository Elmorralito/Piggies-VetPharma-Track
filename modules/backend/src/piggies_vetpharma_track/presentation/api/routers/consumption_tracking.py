"""Consumption & purchase tracker HTTP routes (read-only, derived at request time)."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from piggies_vetpharma_track.application.use_cases.list_consumption_tracking import (
    ListConsumptionTrackingCommand,
    ListConsumptionTrackingHandler,
    TrackedMetric,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_list_consumption_tracking_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.consumption_tracking import (
    ConsumptionTrackingListResponse,
    TrackedMetricResponse,
    TrackingHistoryPointResponse,
    TrackingRowResponse,
)

router = APIRouter(prefix="/v1/consumption-tracking", tags=["consumption-tracking"])

_PERIOD_OFFSETS = {"current": 0, "previous": 1}


def _to_metric(metric: TrackedMetric) -> TrackedMetricResponse:
    band = metric.evaluation.band
    return TrackedMetricResponse(
        current=metric.evaluation.current,
        baseline=band.baseline if band else None,
        lower=band.lower if band else None,
        upper=band.upper if band else None,
        status=metric.evaluation.status,  # type: ignore[arg-type]
        history=[
            TrackingHistoryPointResponse(period_start=point.period_start, quantity=point.quantity)
            for point in metric.history
        ],
    )


@router.get("", response_model=ConsumptionTrackingListResponse)
def list_consumption_tracking(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        ListConsumptionTrackingHandler,
        Depends(get_list_consumption_tracking_handler),
    ],
    period: Annotated[Literal["current", "previous"], Query()] = "current",
    site_id: Annotated[UUID | None, Query()] = None,
    item_id: Annotated[UUID | None, Query()] = None,
    alerts_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
) -> ConsumptionTrackingListResponse:
    """Ordered (confirmed POs), received, and consumed quantities per item/site against the rolling band."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=ListConsumptionTrackingCommand(
            period_offset=_PERIOD_OFFSETS[period],
            site_id=site_id,
            item_id=item_id,
            alerts_only=alerts_only,
            limit=limit,
        ),
    )
    window = result.window
    return ConsumptionTrackingListResponse(
        granularity=window.granularity,  # type: ignore[arg-type]
        lookback_periods=window.lookback_periods,
        tolerance_mode=window.tolerance_mode,  # type: ignore[arg-type]
        tolerance_value=window.tolerance_value,
        items=[
            TrackingRowResponse(
                item_id=row.scope.item_id,
                item_code=row.scope.item_code,
                item_name=row.scope.item_name,
                quantity_uom=row.scope.quantity_uom,
                site_id=row.scope.site_id,
                site_code=row.scope.site_code,
                site_name=row.scope.site_name,
                period_start=row.period_start,
                period_end=row.period_end,
                period_complete=row.period_complete,
                has_alert=row.has_alert,
                ordered=_to_metric(row.ordered),
                consumed=_to_metric(row.consumed),
                received=_to_metric(row.received),
                received_from_suppliers=row.received_from_suppliers,
                received_from_transfers=row.received_from_transfers,
            )
            for row in result.items
        ],
        limit=limit,
    )
