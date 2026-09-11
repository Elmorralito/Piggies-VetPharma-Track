"""Domain unit tests for signed ledger movement quantities."""

from __future__ import annotations

from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_ADJUSTMENT,
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
    assert_signed_quantity_for_movement,
)


def test_receipt_requires_positive_quantity() -> None:
    assert_signed_quantity_for_movement(
        movement_type=MOVEMENT_TYPE_RECEIPT,
        quantity=Decimal("10"),
    )
    with pytest.raises(ValueError):
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_RECEIPT,
            quantity=Decimal("-1"),
        )


def test_consumption_requires_negative_quantity() -> None:
    assert_signed_quantity_for_movement(
        movement_type=MOVEMENT_TYPE_CONSUMPTION,
        quantity=Decimal("-5"),
    )
    with pytest.raises(ValueError):
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_CONSUMPTION,
            quantity=Decimal("5"),
        )


def test_adjustment_rejects_zero() -> None:
    with pytest.raises(ValueError):
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_ADJUSTMENT,
            quantity=Decimal("0"),
        )
