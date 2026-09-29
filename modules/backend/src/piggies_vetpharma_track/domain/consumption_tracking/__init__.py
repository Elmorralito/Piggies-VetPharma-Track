"""Consumption and purchase tracking against a rolling weekly/monthly baseline."""

from piggies_vetpharma_track.domain.consumption_tracking.band import (
    TRACKING_ALERT_STATUSES,
    TRACKING_STATUS_ABOVE,
    TRACKING_STATUS_BELOW,
    TRACKING_STATUS_INSUFFICIENT_HISTORY,
    TRACKING_STATUS_WITHIN,
    MetricEvaluation,
    TrackingBand,
    classify,
    compute_band,
    evaluate_metric,
)
from piggies_vetpharma_track.domain.consumption_tracking.periods import (
    lookback_period_starts,
    period_start,
    shift_period,
)
from piggies_vetpharma_track.domain.consumption_tracking.window import (
    MAX_LOOKBACK_PERIODS,
    MIN_LOOKBACK_PERIODS,
    TOLERANCE_MODE_PERCENT,
    TOLERANCE_MODE_STDDEV,
    TOLERANCE_MODES,
    TRACKING_GRANULARITIES,
    TRACKING_GRANULARITY_MONTH,
    TRACKING_GRANULARITY_WEEK,
    TrackingWindow,
)

__all__ = [
    "MAX_LOOKBACK_PERIODS",
    "MIN_LOOKBACK_PERIODS",
    "TOLERANCE_MODES",
    "TOLERANCE_MODE_PERCENT",
    "TOLERANCE_MODE_STDDEV",
    "TRACKING_ALERT_STATUSES",
    "TRACKING_GRANULARITIES",
    "TRACKING_GRANULARITY_MONTH",
    "TRACKING_GRANULARITY_WEEK",
    "TRACKING_STATUS_ABOVE",
    "TRACKING_STATUS_BELOW",
    "TRACKING_STATUS_INSUFFICIENT_HISTORY",
    "TRACKING_STATUS_WITHIN",
    "MetricEvaluation",
    "TrackingBand",
    "TrackingWindow",
    "classify",
    "compute_band",
    "evaluate_metric",
    "lookback_period_starts",
    "period_start",
    "shift_period",
]
