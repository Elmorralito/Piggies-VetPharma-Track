"""Deterministic FEFO lot allocation (FR-4.2).

Order: earliest expiry first (null expiry last), then oldest receipt, then lot id.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.domain.lots.errors import InsufficientStockError


@dataclass(frozen=True, slots=True)
class LotAvailability:
    """On-hand quantity for one lot at a location (derived from the ledger)."""

    lot_id: UUID
    quantity_on_hand: Decimal
    expiry_date: date | None
    received_at: datetime


@dataclass(frozen=True, slots=True)
class FefoAllocation:
    """One lot slice of a consumption demand."""

    lot_id: UUID
    quantity: Decimal  # positive magnitude to consume from this lot


def fefo_sort_key(lot: LotAvailability) -> tuple[date, datetime, str]:
    """Stable FEFO ordering key (null expiry sorts after any real expiry)."""
    expiry = lot.expiry_date if lot.expiry_date is not None else date.max
    return (expiry, lot.received_at, str(lot.lot_id))


def allocate_fefo(
    *,
    lots: list[LotAvailability],
    quantity_needed: Decimal,
) -> list[FefoAllocation]:
    """Allocate ``quantity_needed`` (> 0) across lots in FEFO order.

    Raises ``InsufficientStockError`` when available stock cannot cover demand.
    """
    if quantity_needed <= 0:
        raise ValueError("quantity_needed must be positive")

    ordered = sorted(
        (lot for lot in lots if lot.quantity_on_hand > 0),
        key=fefo_sort_key,
    )
    remaining = quantity_needed
    allocations: list[FefoAllocation] = []
    for lot in ordered:
        take = min(lot.quantity_on_hand, remaining)
        allocations.append(FefoAllocation(lot_id=lot.lot_id, quantity=take))
        remaining -= take
        if remaining == 0:
            return allocations

    available = quantity_needed - remaining
    raise InsufficientStockError(
        details={
            "quantity_needed": str(quantity_needed),
            "quantity_available": str(available),
        },
    )
