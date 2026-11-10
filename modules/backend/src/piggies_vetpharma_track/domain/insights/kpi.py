"""KPI arithmetic for Insights. Pure functions over numbers already read from the ledger.

Nothing here is stored. Every figure is derived again at read time, so it can
never disagree with the append-only ledger.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

_ZERO = Decimal(0)
_HUNDRED = Decimal(100)

COVER_OK = "ok"
COVER_STOCK_OUT = "stock_out"
COVER_AT_RISK = "at_risk"
COVER_EXCESS = "excess"
COVER_NO_RECENT_USE = "no_recent_use"
COVER_STATUSES: tuple[str, ...] = (COVER_OK, COVER_STOCK_OUT, COVER_AT_RISK, COVER_EXCESS, COVER_NO_RECENT_USE)


def average_daily_demand(consumed: Decimal, days: int) -> Decimal:
    """Consumption per day over a basis of ``days``. A non-positive basis means no demand is known."""
    if days <= 0:
        return _ZERO
    return consumed / Decimal(days)


def days_of_cover(on_hand: Decimal, daily_demand: Decimal) -> Decimal | None:
    """How many days ``on_hand`` lasts at ``daily_demand``. ``None`` when there is no recent use."""
    if daily_demand <= 0:
        return None
    return max(on_hand, _ZERO) / daily_demand


@dataclass(frozen=True, slots=True)
class CoverAssessment:
    """One item at one place: how long stock lasts and what that means."""

    status: str
    cover_days: Decimal | None
    excess_quantity: Decimal


def normalise_cover_limits(min_days: Decimal, max_days: Decimal) -> tuple[Decimal, Decimal]:
    """Keep the excess limit above the at-risk limit.

    Overrides are validated one at a time, so a site minimum can end up above a
    tenant maximum. The reads then widen the maximum instead of failing.
    """
    return min_days, max(max_days, min_days + 1)


def assess_cover(
    *,
    on_hand: Decimal,
    daily_demand: Decimal,
    min_days: Decimal,
    max_days: Decimal,
) -> CoverAssessment:
    """Classify stock against the effective ``min_days`` (at risk) and ``max_days`` (excess).

    ``stock_out`` is no stock while the item is still being used. Stock with no
    recent use is never called excess: without demand there is no basis, so it is
    reported as ``no_recent_use`` and left to the dormant-stock view.
    """
    cover = days_of_cover(on_hand, daily_demand)
    if cover is None:
        return CoverAssessment(COVER_NO_RECENT_USE, None, _ZERO)
    if on_hand <= 0:
        return CoverAssessment(COVER_STOCK_OUT, _ZERO, _ZERO)
    if cover < min_days:
        return CoverAssessment(COVER_AT_RISK, cover, _ZERO)
    if cover > max_days:
        return CoverAssessment(COVER_EXCESS, cover, max(on_hand - max_days * daily_demand, _ZERO))
    return CoverAssessment(COVER_OK, cover, _ZERO)


def pro_rata_value(value: Decimal, *, part: Decimal, whole: Decimal) -> Decimal:
    """``part`` of ``whole`` priced at the average cost implied by ``value``. Zero when ``whole`` is zero."""
    if whole <= 0:
        return _ZERO
    return value * part / whole


def waste_rate(waste_cost: Decimal, consumed_cost: Decimal, *, min_cost: Decimal = _ZERO) -> Decimal | None:
    """Waste as a percentage of everything that left stock (consumed plus wasted).

    Hidden (``None``) when the denominator is below ``min_cost``, because a few
    small movements would swing the rate and mislead.
    """
    denominator = consumed_cost + waste_cost
    if denominator <= 0 or denominator < min_cost:
        return None
    return waste_cost / denominator * _HUNDRED


def percent_change(current: Decimal, previous: Decimal) -> Decimal | None:
    """Relative change versus ``previous`` in percent. ``None`` when there is nothing to compare to."""
    if previous == 0:
        return None
    return (current - previous) / abs(previous) * _HUNDRED


def purchased_vs_consumed(received: Decimal, consumed: Decimal) -> Decimal | None:
    """Received over consumed quantity. ``None`` when nothing was consumed."""
    if consumed <= 0:
        return None
    return received / consumed
