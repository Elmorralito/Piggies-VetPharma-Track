"""Consumption & purchase tracker response schemas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from piggies_vetpharma_track.presentation.api.schemas.insights import ScopeSummaryResponse

TrackingStatus = Literal["within", "above", "below", "insufficient_history"]
TrackingGrain = Literal["site", "barn"]


class ChartMetricBandResponse(BaseModel):
    """Rolling moving-average band for one metric in one chart bucket."""

    baseline: Decimal | None = None
    lower: Decimal | None = None
    upper: Decimal | None = None


class ChartPointResponse(BaseModel):
    """Ordered, received, and consumed quantity in one chart bucket. ``ordered`` is null at barn grain."""

    period_start: date
    ordered: Decimal | None
    received: Decimal
    consumed: Decimal
    ratio: Decimal | None = None
    ordered_band: ChartMetricBandResponse = ChartMetricBandResponse()
    received_band: ChartMetricBandResponse = ChartMetricBandResponse()
    consumed_band: ChartMetricBandResponse = ChartMetricBandResponse()
    ratio_band: ChartMetricBandResponse = ChartMetricBandResponse()


class TrackingHistoryPointResponse(BaseModel):
    """Quantity in one lookback period."""

    period_start: date
    quantity: Decimal


class TrackedMetricResponse(BaseModel):
    """Current-period quantity against its rolling band (band fields null without enough history).

    ``alerting`` is false when the metric is silenced for this row (``tracking_metrics_alerting``):
    its status is still computed and shown, but it never raises an alert.
    """

    current: Decimal
    baseline: Decimal | None
    lower: Decimal | None
    upper: Decimal | None
    status: TrackingStatus
    alerting: bool = True
    history: list[TrackingHistoryPointResponse]


class BandRulesResponse(BaseModel):
    """The band this row was judged against, and the level that supplied each rule."""

    lookback_periods: int
    tolerance_mode: Literal["percent", "stddev"]
    tolerance_value: Decimal
    alerting_metrics: list[str]
    levels: dict[str, str] = Field(description="Setting key → item, item_class, site, tenant, or system.")


class TrackingRowResponse(BaseModel):
    """Ordered, received, and consumed evaluation for one item at one site, or one barn at barn grain.

    ``ordered`` = lines on confirmed, non-cancelled POs bucketed by purchase (invoice) date at the destination
    site; null at barn grain because a purchase order has no barn.
    ``received`` = supplier receipts + transfers in from another site (another barn at barn grain);
    the breakdown covers the selected period.
    """

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    site_name: str
    barn_id: UUID | None = None
    barn_code: str | None = None
    barn_name: str | None = None
    period_start: date
    period_end: date
    period_complete: bool
    has_alert: bool
    ordered: TrackedMetricResponse | None
    consumed: TrackedMetricResponse
    received: TrackedMetricResponse
    ratio: TrackedMetricResponse | None = None
    received_from_suppliers: Decimal
    received_from_transfers: Decimal
    band: BandRulesResponse
    chart: list[ChartPointResponse] = []


class ConsumptionTrackingListResponse(BaseModel):
    """Tracker rows plus the tenant window that produced them.

    ``chart_unit`` is the bucket periodicity when a display window was requested.
    Alerts use ``granularity`` and each row's ``band`` (the tenant window unless an override applies).
    """

    granularity: Literal["week", "month"]
    lookback_periods: int
    tolerance_mode: Literal["percent", "stddev"]
    tolerance_value: Decimal
    grain: TrackingGrain = "site"
    scope: ScopeSummaryResponse | None = None
    notes: list[str] = []
    chart_unit: Literal["day", "week", "month"] | None = None
    chart_from: date | None = None
    chart_to: date | None = None
    items: list[TrackingRowResponse]
    limit: int


class MetricAlertCountResponse(BaseModel):
    """Rows where one metric is above (current period) or below (last complete period) its band."""

    metric: Literal["ordered", "received", "consumed", "consumption_purchase_ratio"]
    above: int
    below: int


class ConsumptionTrackingSummaryResponse(BaseModel):
    """The Panel's cards.

    ``above`` counts rows over their band in the current period; ``below`` counts rows under it
    in the last complete period. ``insufficient_history`` counts current rows without a baseline.
    ``stock_outs`` counts places with nothing on hand that were used in their trailing window.
    ``replenishment_drafts`` is null when the replenishment module is off.
    """

    granularity: Literal["week", "month"]
    lookback_periods: int
    tolerance_mode: Literal["percent", "stddev"]
    tolerance_value: Decimal
    grain: TrackingGrain
    scope: ScopeSummaryResponse
    notes: list[str]
    rows: int
    above: int
    below: int
    insufficient_history: int
    by_metric: list[MetricAlertCountResponse]
    stock_outs: int
    replenishment_drafts: int | None = None
