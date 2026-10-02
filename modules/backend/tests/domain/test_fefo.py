"""Domain unit tests for deterministic FEFO allocation."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.lots import (
    InsufficientStockError,
    LotAvailability,
    allocate_fefo,
    allocate_single_lot,
)


def _lot(
    *,
    qty: str,
    expiry: date | None,
    received_day: int,
) -> LotAvailability:
    return LotAvailability(
        lot_id=uuid4(),
        quantity_on_hand=Decimal(qty),
        expiry_date=expiry,
        received_at=datetime(2026, 1, received_day, tzinfo=UTC),
    )


def test_fefo_prefers_earliest_expiry_then_oldest_receipt() -> None:
    early = _lot(qty="5", expiry=date(2026, 2, 1), received_day=10)
    late = _lot(qty="5", expiry=date(2026, 3, 1), received_day=1)
    null_expiry = _lot(qty="5", expiry=None, received_day=1)
    older_same_expiry = _lot(qty="5", expiry=date(2026, 2, 1), received_day=5)

    allocations = allocate_fefo(
        lots=[late, null_expiry, early, older_same_expiry],
        quantity_needed=Decimal("12"),
    )
    assert [a.lot_id for a in allocations] == [
        older_same_expiry.lot_id,
        early.lot_id,
        late.lot_id,
    ]
    assert [a.quantity for a in allocations] == [
        Decimal("5"),
        Decimal("5"),
        Decimal("2"),
    ]


def test_fefo_rejects_insufficient_stock() -> None:
    only = _lot(qty="3", expiry=date(2026, 2, 1), received_day=1)
    with pytest.raises(InsufficientStockError) as exc:
        allocate_fefo(lots=[only], quantity_needed=Decimal("10"))
    assert exc.value.details["quantity_available"] == "3"


def test_fefo_skips_zero_balance_lots() -> None:
    empty = _lot(qty="0", expiry=date(2026, 1, 1), received_day=1)
    usable = _lot(qty="4", expiry=date(2026, 6, 1), received_day=1)
    allocations = allocate_fefo(lots=[empty, usable], quantity_needed=Decimal("4"))
    assert len(allocations) == 1
    assert allocations[0].lot_id == usable.lot_id


def test_fefo_rejects_non_positive_quantity_needed() -> None:
    only = _lot(qty="3", expiry=date(2026, 2, 1), received_day=1)
    with pytest.raises(ValueError):
        allocate_fefo(lots=[only], quantity_needed=Decimal("0"))


def test_allocate_single_lot_uses_purchased_lot_only() -> None:
    purchased = _lot(qty="8", expiry=date(2026, 6, 1), received_day=1)
    other = _lot(qty="10", expiry=date(2026, 1, 1), received_day=1)
    allocations = allocate_single_lot(
        lots=[purchased, other],
        lot_id=purchased.lot_id,
        quantity_needed=Decimal("5"),
    )
    assert len(allocations) == 1
    assert allocations[0].lot_id == purchased.lot_id
    assert allocations[0].quantity == Decimal("5")


def test_allocate_single_lot_rejects_insufficient() -> None:
    purchased = _lot(qty="2", expiry=date(2026, 6, 1), received_day=1)
    with pytest.raises(InsufficientStockError) as exc:
        allocate_single_lot(
            lots=[purchased],
            lot_id=purchased.lot_id,
            quantity_needed=Decimal("5"),
        )
    assert exc.value.details["quantity_available"] == "2"
