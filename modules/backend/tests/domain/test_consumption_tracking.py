"""Rolling baseline band, bucketing, and alert classification."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.consumption_tracking import (
    TOLERANCE_MODE_PERCENT,
    TOLERANCE_MODE_STDDEV,
    TRACKING_GRANULARITY_MONTH,
    TRACKING_GRANULARITY_WEEK,
    TRACKING_STATUS_ABOVE,
    TRACKING_STATUS_BELOW,
    TRACKING_STATUS_INSUFFICIENT_HISTORY,
    TRACKING_STATUS_WITHIN,
    TrackingBand,
    TrackingWindow,
    classify,
    compute_band,
    evaluate_metric,
    lookback_period_starts,
    period_start,
    shift_period,
)
from piggies_vetpharma_track.domain.consumption_tracking.span import preset_span, range_span


def _window(**overrides: object) -> TrackingWindow:
    values: dict[str, object] = {
        "granularity": TRACKING_GRANULARITY_MONTH,
        "lookback_periods": 3,
        "tolerance_mode": TOLERANCE_MODE_PERCENT,
        "tolerance_value": Decimal(25),
    }
    values.update(overrides)
    return TrackingWindow(**values)  # type: ignore[arg-type]


def test_day_period_is_the_calendar_day() -> None:
    assert period_start(date(2026, 10, 4), "day") == date(2026, 10, 4)
    assert shift_period(date(2026, 10, 1), "day", -1) == date(2026, 9, 30)
    assert shift_period(date(2026, 10, 1), "day", 6) == date(2026, 10, 7)


def test_week_period_starts_on_iso_monday() -> None:
    assert period_start(date(2026, 10, 4), TRACKING_GRANULARITY_WEEK) == date(2026, 9, 28)
    assert period_start(date(2026, 9, 28), TRACKING_GRANULARITY_WEEK) == date(2026, 9, 28)


def test_month_period_start_and_year_rollover() -> None:
    assert period_start(date(2026, 9, 30), TRACKING_GRANULARITY_MONTH) == date(2026, 9, 1)
    assert shift_period(date(2026, 1, 1), TRACKING_GRANULARITY_MONTH, -1) == date(2025, 12, 1)
    assert shift_period(date(2026, 12, 1), TRACKING_GRANULARITY_MONTH, 1) == date(2027, 1, 1)


def test_preset_span_ends_on_today_and_range_infers_days() -> None:
    span = preset_span(date(2026, 10, 4), "day", 3)
    assert span.starts == (date(2026, 10, 2), date(2026, 10, 3), date(2026, 10, 4))
    ranged = range_span(date(2026, 10, 1), date(2026, 10, 3))
    assert ranged.unit == "day"
    assert ranged.starts == (date(2026, 10, 1), date(2026, 10, 2), date(2026, 10, 3))
    with pytest.raises(ValueError):
        range_span(date(2026, 10, 3), date(2026, 10, 1))


def test_resolve_chart_span_allows_finer_bucket_inside_window() -> None:
    from piggies_vetpharma_track.domain.consumption_tracking.span import resolve_chart_span

    span = resolve_chart_span(
        today=date(2026, 10, 1),
        window_unit="month",
        count=3,
        start=None,
        end=None,
        bucket="week",
    )
    assert span.unit == "week"
    assert span.first == date(2026, 8, 1) or span.first <= date(2026, 8, 3)
    assert span.last == date(2026, 9, 28)
    with pytest.raises(ValueError):
        resolve_chart_span(
            today=date(2026, 10, 1),
            window_unit="week",
            count=3,
            start=None,
            end=None,
            bucket="month",
        )


def test_lookback_starts_are_oldest_first_and_exclude_current() -> None:
    starts = lookback_period_starts(date(2026, 3, 1), TRACKING_GRANULARITY_MONTH, 3)
    assert starts == (date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1))
    weeks = lookback_period_starts(date(2026, 9, 28), TRACKING_GRANULARITY_WEEK, 2)
    assert weeks == (date(2026, 9, 14), date(2026, 9, 21))


def test_percent_band() -> None:
    band = compute_band(
        [Decimal(80), Decimal(100), Decimal(120)],
        tolerance_mode=TOLERANCE_MODE_PERCENT,
        tolerance_value=Decimal(25),
    )
    assert band == TrackingBand(baseline=Decimal(100), lower=Decimal(75), upper=Decimal(125))


def test_stddev_band_lower_clamped_at_zero() -> None:
    band = compute_band(
        [Decimal(0), Decimal(10)],
        tolerance_mode=TOLERANCE_MODE_STDDEV,
        tolerance_value=Decimal(2),
    )
    assert band.baseline == Decimal(5)
    assert band.lower == Decimal(0)
    assert band.upper == Decimal(15)


def test_zero_baseline_flags_any_positive_quantity() -> None:
    band = compute_band([Decimal(0)] * 3, tolerance_mode=TOLERANCE_MODE_PERCENT, tolerance_value=Decimal(25))
    assert classify(Decimal("0.5"), band, period_complete=False) == TRACKING_STATUS_ABOVE
    assert classify(Decimal(0), band, period_complete=True) == TRACKING_STATUS_WITHIN


def test_below_only_raised_for_complete_period() -> None:
    band = TrackingBand(baseline=Decimal(100), lower=Decimal(75), upper=Decimal(125))
    assert classify(Decimal(10), band, period_complete=False) == TRACKING_STATUS_WITHIN
    assert classify(Decimal(10), band, period_complete=True) == TRACKING_STATUS_BELOW
    assert classify(Decimal(126), band, period_complete=False) == TRACKING_STATUS_ABOVE
    assert classify(Decimal(125), band, period_complete=True) == TRACKING_STATUS_WITHIN


def test_evaluate_requires_full_lookback() -> None:
    result = evaluate_metric(
        current=Decimal(500),
        history=[Decimal(100), Decimal(100)],
        window=_window(),
        period_complete=True,
    )
    assert result.status == TRACKING_STATUS_INSUFFICIENT_HISTORY
    assert result.band is None


def test_evaluate_uses_latest_lookback_periods() -> None:
    result = evaluate_metric(
        current=Decimal(200),
        history=[Decimal(1000), Decimal(100), Decimal(100), Decimal(100)],
        window=_window(),
        period_complete=True,
    )
    assert result.band is not None
    assert result.band.baseline == Decimal(100)
    assert result.status == TRACKING_STATUS_ABOVE


@pytest.mark.parametrize(
    "overrides",
    [
        {"granularity": "day"},
        {"lookback_periods": 0},
        {"lookback_periods": 25},
        {"tolerance_mode": "ratio"},
        {"tolerance_value": Decimal(-1)},
    ],
)
def test_window_rejects_invalid_config(overrides: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        _window(**overrides)
