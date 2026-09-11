"""Near-expiry lot detection predicates (FR-4.5)."""

from __future__ import annotations

from datetime import date, timedelta


def is_nearing_expiry(
    *,
    expiry_date: date | None,
    as_of: date,
    within_days: int,
) -> bool:
    """True when ``expiry_date`` falls in ``[as_of, as_of + within_days]`` inclusive.

    Lots without expiry never qualify. ``within_days`` must be >= 0.
    """
    if within_days < 0:
        raise ValueError("within_days must be >= 0")
    if expiry_date is None:
        return False
    horizon = as_of + timedelta(days=within_days)
    return as_of <= expiry_date <= horizon
