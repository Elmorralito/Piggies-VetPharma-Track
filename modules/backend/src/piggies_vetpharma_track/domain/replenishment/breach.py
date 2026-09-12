"""Reorder-breach predicates for draft generation (FR-7.4)."""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.replenishment.reorder_point import derive_reorder_point


def is_reorder_breached(*, stock_on_hand: Decimal, reorder_point: Decimal) -> bool:
    """True when on-hand stock has fallen to or below the reorder point."""
    return stock_on_hand <= reorder_point


def suggested_replenishment_qty(
    *,
    stock_on_hand: Decimal,
    average_daily_demand: Decimal,
    lead_time_days: Decimal,
    safety_stock: Decimal,
) -> Decimal:
    """Quantity needed to restore stock to the derived reorder point (floor 0)."""
    reorder_point = derive_reorder_point(
        average_daily_demand=average_daily_demand,
        lead_time_days=lead_time_days,
        safety_stock=safety_stock,
    )
    gap = reorder_point - stock_on_hand
    return gap if gap > 0 else Decimal("0")
