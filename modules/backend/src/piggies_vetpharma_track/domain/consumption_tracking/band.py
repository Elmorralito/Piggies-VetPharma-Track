"""Rolling baseline band and alert classification (derived, never stored)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from piggies_vetpharma_track.domain.consumption_tracking.window import (
    TOLERANCE_MODE_PERCENT,
    TOLERANCE_MODE_STDDEV,
    TrackingWindow,
)

TRACKING_STATUS_WITHIN = "within"
TRACKING_STATUS_ABOVE = "above"
TRACKING_STATUS_BELOW = "below"
TRACKING_STATUS_INSUFFICIENT_HISTORY = "insufficient_history"
TRACKING_ALERT_STATUSES: frozenset[str] = frozenset({TRACKING_STATUS_ABOVE, TRACKING_STATUS_BELOW})

_QUANTUM = Decimal("0.000001")
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class TrackingBand:
    """Moving-average baseline with inclusive lower/upper bounds."""

    baseline: Decimal
    lower: Decimal
    upper: Decimal


@dataclass(frozen=True, slots=True)
class MetricEvaluation:
    """Current-period quantity classified against its rolling band."""

    current: Decimal
    status: str
    band: TrackingBand | None


def compute_band(history: Sequence[Decimal], *, tolerance_mode: str, tolerance_value: Decimal) -> TrackingBand:
    """Average ``history`` and widen it by the tolerance rule. Lower bound never goes below zero."""
    if not history:
        raise ValueError("history must contain at least one period")
    mean = sum(history, _ZERO) / len(history)
    if tolerance_mode == TOLERANCE_MODE_PERCENT:
        delta = mean * tolerance_value / Decimal(100)
    elif tolerance_mode == TOLERANCE_MODE_STDDEV:
        variance = sum(((value - mean) ** 2 for value in history), _ZERO) / len(history)
        delta = tolerance_value * variance.sqrt()
    else:
        raise ValueError(f"unknown tolerance mode: {tolerance_mode}")
    return TrackingBand(
        baseline=mean.quantize(_QUANTUM),
        lower=max(_ZERO, mean - delta).quantize(_QUANTUM),
        upper=(mean + delta).quantize(_QUANTUM),
    )


def classify(value: Decimal, band: TrackingBand, *, period_complete: bool) -> str:
    """ABOVE is conclusive mid-period; BELOW is only raised once the period has closed."""
    if value > band.upper:
        return TRACKING_STATUS_ABOVE
    if period_complete and value < band.lower:
        return TRACKING_STATUS_BELOW
    return TRACKING_STATUS_WITHIN


def evaluate_metric(
    *,
    current: Decimal,
    history: Sequence[Decimal],
    window: TrackingWindow,
    period_complete: bool,
) -> MetricEvaluation:
    """Classify ``current`` when ``history`` covers the full lookback window."""
    if len(history) < window.lookback_periods:
        return MetricEvaluation(current=current, status=TRACKING_STATUS_INSUFFICIENT_HISTORY, band=None)
    band = compute_band(
        history[-window.lookback_periods :],
        tolerance_mode=window.tolerance_mode,
        tolerance_value=window.tolerance_value,
    )
    return MetricEvaluation(
        current=current,
        status=classify(current, band, period_complete=period_complete),
        band=band,
    )
