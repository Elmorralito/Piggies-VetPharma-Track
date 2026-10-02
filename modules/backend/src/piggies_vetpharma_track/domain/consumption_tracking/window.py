"""Tenant-configurable rolling window for consumption/purchase tracking."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

TRACKING_GRANULARITY_WEEK = "week"
TRACKING_GRANULARITY_MONTH = "month"
TRACKING_GRANULARITIES: frozenset[str] = frozenset({TRACKING_GRANULARITY_WEEK, TRACKING_GRANULARITY_MONTH})

# percent: band = baseline ± value% of baseline; stddev: band = baseline ± value·σ of history.
TOLERANCE_MODE_PERCENT = "percent"
TOLERANCE_MODE_STDDEV = "stddev"
TOLERANCE_MODES: frozenset[str] = frozenset({TOLERANCE_MODE_PERCENT, TOLERANCE_MODE_STDDEV})

MIN_LOOKBACK_PERIODS = 1
MAX_LOOKBACK_PERIODS = 24


@dataclass(frozen=True, slots=True)
class TrackingWindow:
    """Granularity, lookback length, and tolerance rule for the rolling baseline."""

    granularity: str
    lookback_periods: int
    tolerance_mode: str
    tolerance_value: Decimal

    def __post_init__(self) -> None:
        if self.granularity not in TRACKING_GRANULARITIES:
            raise ValueError(f"unknown tracking granularity: {self.granularity}")
        if not MIN_LOOKBACK_PERIODS <= self.lookback_periods <= MAX_LOOKBACK_PERIODS:
            raise ValueError(
                f"lookback_periods must be between {MIN_LOOKBACK_PERIODS} and {MAX_LOOKBACK_PERIODS}",
            )
        if self.tolerance_mode not in TOLERANCE_MODES:
            raise ValueError(f"unknown tolerance mode: {self.tolerance_mode}")
        if self.tolerance_value < 0:
            raise ValueError("tolerance_value must be non-negative")
