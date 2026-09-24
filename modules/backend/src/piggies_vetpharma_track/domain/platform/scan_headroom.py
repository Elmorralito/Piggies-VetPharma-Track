"""Scheduled-scan headroom helpers (NFR-2.3).

Scans must finish with at least 50% of their interval remaining.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScanHeadroom:
    """Duration vs configured interval for one scheduled job run."""

    duration_seconds: float
    interval_seconds: float

    @property
    def headroom_ratio(self) -> float:
        """function headroom_ratio."""
        if self.interval_seconds <= 0:
            return 0.0
        return max(0.0, 1.0 - (self.duration_seconds / self.interval_seconds))

    @property
    def meets_target(self) -> bool:
        """True when duration ≤ 50% of the interval."""
        return self.duration_seconds <= (self.interval_seconds * 0.5)


def evaluate_scan_headroom(*, duration_seconds: float, interval_seconds: float) -> ScanHeadroom:
    """Build a headroom report for one scan execution."""
    return ScanHeadroom(
        duration_seconds=max(0.0, duration_seconds),
        interval_seconds=max(0.0, interval_seconds),
    )
