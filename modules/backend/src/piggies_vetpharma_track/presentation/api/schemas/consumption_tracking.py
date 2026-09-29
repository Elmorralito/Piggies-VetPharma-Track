"""Consumption & purchase tracker response schemas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

TrackingStatus = Literal["within", "above", "below", "insufficient_history"]


class TrackingHistoryPointResponse(BaseModel):
    """Quantity in one lookback period."""

    period_start: date
    quantity: Decimal


class TrackedMetricResponse(BaseModel):
    """Current-period quantity against its rolling band (band fields null without enough history)."""

    current: Decimal
    baseline: Decimal | None
    lower: Decimal | None
    upper: Decimal | None
    status: TrackingStatus
    history: list[TrackingHistoryPointResponse]


class TrackingRowResponse(BaseModel):
    """Ordered, received, and consumed evaluation for one item at one site.

    ``ordered`` = lines on confirmed, non-cancelled POs bucketed by confirmation date at the destination site.
    ``received`` = supplier receipts + transfers in from other sites; the breakdown covers the selected period.
    """

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    site_name: str
    period_start: date
    period_end: date
    period_complete: bool
    has_alert: bool
    ordered: TrackedMetricResponse
    consumed: TrackedMetricResponse
    received: TrackedMetricResponse
    received_from_suppliers: Decimal
    received_from_transfers: Decimal


class ConsumptionTrackingListResponse(BaseModel):
    """Tracker rows plus the tenant window that produced them."""

    granularity: Literal["week", "month"]
    lookback_periods: int
    tolerance_mode: Literal["percent", "stddev"]
    tolerance_value: Decimal
    items: list[TrackingRowResponse]
    limit: int
