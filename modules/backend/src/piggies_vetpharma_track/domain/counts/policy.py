"""Count variance policy helpers (tolerance + distinct-approver threshold)."""

from __future__ import annotations

from decimal import Decimal


def is_within_tolerance(*, variance: Decimal, tolerance: Decimal) -> bool:
    """True when non-zero |variance| is at or below the soft-drift tolerance."""
    if variance == 0:
        return False
    return abs(variance) <= tolerance


def requires_distinct_approver(
    *,
    variance: Decimal,
    approver_threshold: Decimal | None,
) -> bool:
    """True when |variance| exceeds the configured threshold (None = disabled)."""
    if approver_threshold is None:
        return False
    return abs(variance) > approver_threshold
