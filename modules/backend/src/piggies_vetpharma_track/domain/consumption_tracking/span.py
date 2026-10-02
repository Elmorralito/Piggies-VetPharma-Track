"""Display window for the balance chart, independent of the alert lookback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from piggies_vetpharma_track.domain.consumption_tracking.periods import period_start, shift_period

DISPLAY_UNITS: frozenset[str] = frozenset({"day", "week", "month"})
PRESET_COUNTS: frozenset[int] = frozenset({1, 3, 6})
MAX_CHART_BUCKETS = 120

# Smaller rank = finer periodicity.
_UNIT_RANK: dict[str, int] = {"day": 0, "week": 1, "month": 2}
_APPROX_DAYS: dict[str, int] = {"day": 1, "week": 7, "month": 31}


@dataclass(frozen=True, slots=True)
class DisplaySpan:
    """Inclusive period starts, oldest first, in ``unit`` buckets."""

    unit: str
    starts: tuple[date, ...]

    @property
    def first(self) -> date:
        return self.starts[0]

    @property
    def last(self) -> date:
        return self.starts[-1]


def infer_display_unit(start: date, end: date) -> str:
    """Pick a bucket that keeps a custom range readable."""
    span_days = (end - start).days
    if span_days <= 45:
        return "day"
    if span_days <= 180:
        return "week"
    return "month"


def is_finer_or_equal(bucket: str, window_unit: str) -> bool:
    """True when ``bucket`` is the same as or finer than ``window_unit``."""
    if bucket not in DISPLAY_UNITS or window_unit not in DISPLAY_UNITS:
        return False
    return _UNIT_RANK[bucket] <= _UNIT_RANK[window_unit]


def estimate_bucket_count(*, span_days: int, bucket: str) -> int:
    """Rough upper bound on how many ``bucket`` periods fit in ``span_days``."""
    step = _APPROX_DAYS[bucket]
    return max(1, span_days // step + 1)


def preset_span(today: date, unit: str, count: int) -> DisplaySpan:
    """Last ``count`` buckets ending on the period that contains ``today``."""
    if unit not in DISPLAY_UNITS:
        raise ValueError(f"unknown display unit: {unit}")
    if count not in PRESET_COUNTS:
        raise ValueError("preset length must be 1, 3, or 6")
    current = period_start(today, unit)
    starts = tuple(shift_period(current, unit, -offset) for offset in range(count - 1, -1, -1))
    return DisplaySpan(unit=unit, starts=starts)


def preset_calendar_span(today: date, unit: str, count: int) -> tuple[date, date]:
    """Inclusive calendar dates covered by the last ``count`` ``unit`` periods ending today."""
    window = preset_span(today, unit, count)
    last_day = min(today, shift_period(window.last, unit, 1) - timedelta(days=1))
    return window.first, last_day


def allowed_buckets(*, window_unit: str, count: int | None = None, span_days: int | None = None) -> tuple[str, ...]:
    """Bucket units finer than or equal to the window that stay under ``MAX_CHART_BUCKETS``."""
    if window_unit not in DISPLAY_UNITS:
        raise ValueError(f"unknown display unit: {window_unit}")
    if span_days is None:
        if count is None:
            raise ValueError("need count or span_days")
        span_days = _APPROX_DAYS[window_unit] * count
    return tuple(
        unit
        for unit in ("day", "week", "month")
        if is_finer_or_equal(unit, window_unit)
        and estimate_bucket_count(span_days=span_days, bucket=unit) <= MAX_CHART_BUCKETS
    )


def range_span(start: date, end: date, unit: str | None = None) -> DisplaySpan:
    """Buckets covering ``start`` through ``end``, inclusive."""
    if end < start:
        raise ValueError("chart end date is before the start date")
    chosen = unit or infer_display_unit(start, end)
    if chosen not in DISPLAY_UNITS:
        raise ValueError(f"unknown display unit: {chosen}")
    cursor = period_start(start, chosen)
    last = period_start(end, chosen)
    starts: list[date] = []
    while cursor <= last:
        starts.append(cursor)
        if len(starts) > MAX_CHART_BUCKETS:
            raise ValueError(f"chart range exceeds {MAX_CHART_BUCKETS} periods")
        cursor = shift_period(cursor, chosen, 1)
    return DisplaySpan(unit=chosen, starts=tuple(starts))


def resolve_chart_span(
    *,
    today: date,
    window_unit: str | None,
    count: int | None,
    start: date | None,
    end: date | None,
    bucket: str | None,
) -> DisplaySpan:
    """Build the visible chart span: window length × optional finer bucket."""
    if start is not None and end is not None:
        if count is not None:
            raise ValueError("choose a chart preset or a date range, not both")
        chosen = bucket or window_unit or infer_display_unit(start, end)
        if bucket is not None and window_unit is not None and not is_finer_or_equal(bucket, window_unit):
            raise ValueError("chart bucket must be finer than or equal to the window unit")
        return range_span(start, end, chosen)

    if window_unit is None or count is None:
        raise ValueError("chart preset needs a unit and a length of 1, 3, or 6")
    if window_unit not in DISPLAY_UNITS:
        raise ValueError(f"unknown display unit: {window_unit}")
    if count not in PRESET_COUNTS:
        raise ValueError("preset length must be 1, 3, or 6")

    first, last_day = preset_calendar_span(today, window_unit, count)
    chosen = bucket or window_unit
    if not is_finer_or_equal(chosen, window_unit):
        raise ValueError("chart bucket must be finer than or equal to the window unit")
    if chosen not in allowed_buckets(window_unit=window_unit, count=count):
        raise ValueError(f"chart range exceeds {MAX_CHART_BUCKETS} periods at {chosen} granularity")
    if chosen == window_unit:
        return preset_span(today, window_unit, count)
    return range_span(first, last_day, chosen)
