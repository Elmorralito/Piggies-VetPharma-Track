"""Consumption & purchase tracker HTTP routes (read-only, derived at request time)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BeforeValidator

from piggies_vetpharma_track.application.use_cases.list_consumption_tracking import (
    ChartMetricBand,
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
    ChartMetricBandResponse,
    ChartPointResponse,
    ConsumptionTrackingListResponse,
    TrackedMetricResponse,
    TrackingHistoryPointResponse,
    TrackingRowResponse,
)

router = APIRouter(prefix="/v1/consumption-tracking", tags=["consumption-tracking"])

_PERIOD_OFFSETS = {"current": 0, "previous": 1}
_CHART_COUNTS = frozenset({"1", "3", "6"})


def _coerce_chart_count(value: object) -> object:
    """Query strings arrive as text; the preset is an integer 1, 3, or 6."""
    if isinstance(value, str) and value in _CHART_COUNTS:
        return int(value)
    return value


ChartCount = Annotated[Literal[1, 3, 6], BeforeValidator(_coerce_chart_count)]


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


def _to_band(band: ChartMetricBand) -> ChartMetricBandResponse:
    return ChartMetricBandResponse(baseline=band.baseline, lower=band.lower, upper=band.upper)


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
    chart_unit: Annotated[Literal["day", "week", "month"] | None, Query()] = None,
    chart_count: Annotated[ChartCount | None, Query()] = None,
    chart_from: Annotated[date | None, Query()] = None,
    chart_to: Annotated[date | None, Query()] = None,
    chart_bucket: Annotated[Literal["day", "week", "month"] | None, Query()] = None,
) -> ConsumptionTrackingListResponse:
    """Ordered (confirmed POs), received, and consumed quantities per item/site against the rolling band.

    ``chart_count`` + ``chart_unit`` selects the last 1, 3, or 6 days, weeks, or months.
    ``chart_bucket`` may be finer (e.g. weeks inside a 6-month window).
    ``chart_from`` + ``chart_to`` selects an inclusive date range instead. Alerts keep the tenant window.
    """
    try:
        result = handler.handle(
            tenant_id=context.tenant_id,
            command=ListConsumptionTrackingCommand(
                period_offset=_PERIOD_OFFSETS[period],
                site_id=site_id,
                item_id=item_id,
                alerts_only=alerts_only,
                limit=limit,
                chart_unit=chart_unit,
                chart_count=chart_count,
                chart_from=chart_from,
                chart_to=chart_to,
                chart_bucket=chart_bucket,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    window = result.window
    return ConsumptionTrackingListResponse(
        granularity=window.granularity,  # type: ignore[arg-type]
        lookback_periods=window.lookback_periods,
        tolerance_mode=window.tolerance_mode,  # type: ignore[arg-type]
        tolerance_value=window.tolerance_value,
        chart_unit=result.chart_unit,  # type: ignore[arg-type]
        chart_from=result.chart_from,
        chart_to=result.chart_to,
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
                chart=[
                    ChartPointResponse(
                        period_start=point.period_start,
                        ordered=point.ordered,
                        received=point.received,
                        consumed=point.consumed,
                        ordered_band=_to_band(point.ordered_band),
                        received_band=_to_band(point.received_band),
                        consumed_band=_to_band(point.consumed_band),
                    )
                    for point in row.chart
                ],
            )
            for row in result.items
        ],
        limit=limit,
    )
