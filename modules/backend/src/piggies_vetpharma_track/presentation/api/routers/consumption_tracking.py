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
    TrackingRow,
)
from piggies_vetpharma_track.domain.consumption_tracking import TrackingWindow
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_list_consumption_tracking_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.consumption_tracking import (
    BandRulesResponse,
    ChartMetricBandResponse,
    ChartPointResponse,
    ConsumptionTrackingListResponse,
    ConsumptionTrackingSummaryResponse,
    MetricAlertCountResponse,
    TrackedMetricResponse,
    TrackingHistoryPointResponse,
    TrackingRowResponse,
)
from piggies_vetpharma_track.presentation.api.schemas.insights import ScopeSummaryResponse

router = APIRouter(prefix="/v1/consumption-tracking", tags=["consumption-tracking"])

_PERIOD_OFFSETS = {"current": 0, "previous": 1}
_CHART_COUNTS = frozenset({"1", "3", "6"})


def _coerce_chart_count(value: object) -> object:
    """Query strings arrive as text; the preset is an integer 1, 3, or 6."""
    if isinstance(value, str) and value in _CHART_COUNTS:
        return int(value)
    return value


ChartCount = Annotated[Literal[1, 3, 6], BeforeValidator(_coerce_chart_count)]
Grain = Annotated[
    Literal["site", "barn"],
    Query(description="Row grain. At barn grain purchase orders (site grain) are omitted."),
]
Handler = Annotated[ListConsumptionTrackingHandler, Depends(get_list_consumption_tracking_handler)]
Context = Annotated[AuthContext, Depends(get_auth_context)]


def _to_metric(metric: TrackedMetric, *, alerting: bool) -> TrackedMetricResponse:
    band = metric.evaluation.band
    return TrackedMetricResponse(
        current=metric.evaluation.current,
        baseline=band.baseline if band else None,
        lower=band.lower if band else None,
        upper=band.upper if band else None,
        status=metric.evaluation.status,  # type: ignore[arg-type]
        alerting=alerting,
        history=[
            TrackingHistoryPointResponse(period_start=point.period_start, quantity=point.quantity)
            for point in metric.history
        ],
    )


def _to_band(band: ChartMetricBand) -> ChartMetricBandResponse:
    return ChartMetricBandResponse(baseline=band.baseline, lower=band.lower, upper=band.upper)


def _to_row(row: TrackingRow) -> TrackingRowResponse:
    alerting = set(row.band.alerting)
    window = row.band.window
    return TrackingRowResponse(
        item_id=row.scope.item_id,
        item_code=row.scope.item_code,
        item_name=row.scope.item_name,
        item_class=row.scope.item_class,
        quantity_uom=row.scope.quantity_uom,
        site_id=row.scope.site_id,
        site_code=row.scope.site_code,
        site_name=row.scope.site_name,
        barn_id=row.scope.barn_id,
        barn_code=row.scope.barn_code,
        barn_name=row.scope.barn_name,
        period_start=row.period_start,
        period_end=row.period_end,
        period_complete=row.period_complete,
        has_alert=row.has_alert,
        ordered=None if row.ordered is None else _to_metric(row.ordered, alerting="ordered" in alerting),
        consumed=_to_metric(row.consumed, alerting="consumed" in alerting),
        received=_to_metric(row.received, alerting="received" in alerting),
        ratio=None if row.ratio is None else _to_metric(row.ratio, alerting="consumption_purchase_ratio" in alerting),
        received_from_suppliers=row.received_from_suppliers,
        received_from_transfers=row.received_from_transfers,
        band=BandRulesResponse(
            lookback_periods=window.lookback_periods,
            tolerance_mode=window.tolerance_mode,  # type: ignore[arg-type]
            tolerance_value=window.tolerance_value,
            alerting_metrics=list(row.band.alerting),
            levels=dict(row.band.levels),
        ),
        chart=[
            ChartPointResponse(
                period_start=point.period_start,
                ordered=point.ordered,
                received=point.received,
                consumed=point.consumed,
                ratio=point.ratio,
                ordered_band=_to_band(point.ordered_band),
                received_band=_to_band(point.received_band),
                consumed_band=_to_band(point.consumed_band),
                ratio_band=_to_band(point.ratio_band),
            )
            for point in row.chart
        ],
    )


def _window_fields(window: TrackingWindow) -> dict[str, object]:
    return {
        "granularity": window.granularity,
        "lookback_periods": window.lookback_periods,
        "tolerance_mode": window.tolerance_mode,
        "tolerance_value": window.tolerance_value,
    }


@router.get("", response_model=ConsumptionTrackingListResponse)
def list_consumption_tracking(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    context: Context,
    handler: Handler,
    period: Annotated[Literal["current", "previous"], Query()] = "current",
    site_id: Annotated[UUID | None, Query()] = None,
    barn_id: Annotated[UUID | None, Query()] = None,
    item_id: Annotated[UUID | None, Query()] = None,
    grain: Grain = "site",
    alerts_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    chart_unit: Annotated[Literal["day", "week", "month"] | None, Query()] = None,
    chart_count: Annotated[ChartCount | None, Query()] = None,
    chart_from: Annotated[date | None, Query()] = None,
    chart_to: Annotated[date | None, Query()] = None,
    chart_bucket: Annotated[Literal["day", "week", "month"] | None, Query()] = None,
) -> ConsumptionTrackingListResponse:
    """Ordered (confirmed POs), received, and consumed quantities per item and site (or barn) against the band.

    ``chart_count`` + ``chart_unit`` selects the last 1, 3, or 6 days, weeks, or months.
    ``chart_bucket`` may be finer (e.g. weeks inside a 6-month window).
    ``chart_from`` + ``chart_to`` selects an inclusive date range instead. Alerts keep each row's band.
    The horizon is the caller's Insights scope; ``site_id`` outside it is refused.
    """
    try:
        result = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=ListConsumptionTrackingCommand(
                period_offset=_PERIOD_OFFSETS[period],
                site_id=site_id,
                barn_id=barn_id,
                item_id=item_id,
                grain=grain,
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
    return ConsumptionTrackingListResponse.model_validate(
        {
            **_window_fields(result.window),
            "grain": result.grain,
            "scope": None if result.scope is None else ScopeSummaryResponse.model_validate(result.scope),
            "notes": list(result.notes),
            "chart_unit": result.chart_unit,
            "chart_from": result.chart_from,
            "chart_to": result.chart_to,
            "items": [_to_row(row) for row in result.items],
            "limit": limit,
        }
    )


@router.get("/summary", response_model=ConsumptionTrackingSummaryResponse)
def summarize_consumption_tracking(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    context: Context,
    handler: Handler,
    site_id: Annotated[UUID | None, Query()] = None,
    barn_id: Annotated[UUID | None, Query()] = None,
    item_id: Annotated[UUID | None, Query()] = None,
    grain: Grain = "site",
) -> ConsumptionTrackingSummaryResponse:
    """Counts for the Panel cards: above band now, below band last period, no baseline, stock-outs, drafts.

    No rows and no chart, so it stays small and fast. Fetch the alert rows with ``alerts_only=true``.
    """
    try:
        summary = handler.summarize(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=ListConsumptionTrackingCommand(site_id=site_id, barn_id=barn_id, item_id=item_id, grain=grain),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ConsumptionTrackingSummaryResponse.model_validate(
        {
            **_window_fields(summary.window),
            "grain": summary.grain,
            "scope": ScopeSummaryResponse.model_validate(summary.scope),
            "notes": list(summary.notes),
            "rows": summary.rows,
            "above": summary.above,
            "below": summary.below,
            "insufficient_history": summary.insufficient_history,
            "by_metric": [
                MetricAlertCountResponse(metric=count.metric, above=count.above, below=count.below)  # type: ignore[arg-type]
                for count in summary.by_metric
            ],
            "stock_outs": summary.stock_outs,
            "replenishment_drafts": summary.replenishment_drafts,
        }
    )
