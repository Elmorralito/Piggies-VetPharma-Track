"""Calendar bucketing for tracking periods (ISO weeks starting Monday, calendar months)."""

from __future__ import annotations

from datetime import date, timedelta

from piggies_vetpharma_track.domain.consumption_tracking.window import (
    TRACKING_GRANULARITY_MONTH,
    TRACKING_GRANULARITY_WEEK,
)

DISPLAY_UNIT_DAY = "day"


def period_start(day: date, granularity: str) -> date:
    """Return the first day of the period containing ``day``."""
    if granularity == DISPLAY_UNIT_DAY:
        return day
    if granularity == TRACKING_GRANULARITY_WEEK:
        return day - timedelta(days=day.weekday())
    if granularity == TRACKING_GRANULARITY_MONTH:
        return day.replace(day=1)
    raise ValueError(f"unknown tracking granularity: {granularity}")


def shift_period(start: date, granularity: str, offset: int) -> date:
    """Move a period start by ``offset`` whole periods (negative = back in time)."""
    if granularity == DISPLAY_UNIT_DAY:
        return start + timedelta(days=offset)
    if granularity == TRACKING_GRANULARITY_WEEK:
        return start + timedelta(weeks=offset)
    if granularity == TRACKING_GRANULARITY_MONTH:
        month_index = start.year * 12 + (start.month - 1) + offset
        return date(month_index // 12, month_index % 12 + 1, 1)
    raise ValueError(f"unknown tracking granularity: {granularity}")


def lookback_period_starts(current_start: date, granularity: str, count: int) -> tuple[date, ...]:
    """Return the ``count`` period starts preceding ``current_start``, oldest first."""
    return tuple(shift_period(current_start, granularity, -offset) for offset in range(count, 0, -1))
