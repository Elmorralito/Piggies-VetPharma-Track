"""Derive reorder points from stock-policy inputs (FR-7.1).

Reorder point is never an independently editable stored value. Callers must
compute it from demand, lead time, and safety stock every time.
"""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.replenishment.errors import InvalidStockPolicyInputError

_ZERO = Decimal("0")


def derive_reorder_point(
    *,
    average_daily_demand: Decimal,
    lead_time_days: Decimal,
    safety_stock: Decimal,
) -> Decimal:
    """Return ``demand × lead_time_days + safety_stock``.

    All inputs must be finite and non-negative. Lead time is expressed in days
    (may be fractional for partial-day lead times).
    """
    _assert_nonnegative("average_daily_demand", average_daily_demand)
    _assert_nonnegative("lead_time_days", lead_time_days)
    _assert_nonnegative("safety_stock", safety_stock)
    return average_daily_demand * lead_time_days + safety_stock


def assert_valid_policy_inputs(
    *,
    average_daily_demand: Decimal,
    lead_time_days: Decimal,
    safety_stock: Decimal,
    quantity_uom: str,
) -> None:
    """Validate inputs that may be persisted on ``stock_policy``."""
    _assert_nonnegative("average_daily_demand", average_daily_demand)
    _assert_nonnegative("lead_time_days", lead_time_days)
    _assert_nonnegative("safety_stock", safety_stock)
    if not quantity_uom.strip():
        raise InvalidStockPolicyInputError(
            message="quantity_uom must be non-empty",
            details={"quantity_uom": quantity_uom},
        )


def _assert_nonnegative(name: str, value: Decimal) -> None:
    """Reject non-Decimal, non-finite, or negative policy inputs."""
    if not isinstance(value, Decimal):
        raise InvalidStockPolicyInputError(
            message=f"{name} must be a Decimal",
            details={name: repr(value)},
        )
    if value.is_nan() or value.is_infinite():
        raise InvalidStockPolicyInputError(
            message=f"{name} must be finite",
            details={name: str(value)},
        )
    if value < _ZERO:
        raise InvalidStockPolicyInputError(
            message=f"{name} must be >= 0",
            details={name: str(value)},
        )
