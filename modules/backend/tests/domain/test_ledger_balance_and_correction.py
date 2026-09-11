"""Domain unit tests for derived stock and linked corrections."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.ledger import (
    CorrectionQuantityMismatchError,
    LinkedCorrectionRequiredError,
    assert_linked_correction,
    derive_stock_on_hand,
)


def test_derive_stock_on_hand_sums_signed_quantities() -> None:
    assert derive_stock_on_hand([]) == Decimal("0")
    assert derive_stock_on_hand([Decimal("10"), Decimal("-3"), Decimal("-2")]) == Decimal("5")


def test_linked_correction_requires_parent_id() -> None:
    with pytest.raises(LinkedCorrectionRequiredError):
        assert_linked_correction(
            corrects_transaction_id=None,
            original_quantity=Decimal("10"),
            offset_quantity=Decimal("-10"),
        )


def test_linked_correction_must_fully_negate() -> None:
    parent = uuid4()
    assert_linked_correction(
        corrects_transaction_id=parent,
        original_quantity=Decimal("10"),
        offset_quantity=Decimal("-10"),
    )
    with pytest.raises(CorrectionQuantityMismatchError):
        assert_linked_correction(
            corrects_transaction_id=parent,
            original_quantity=Decimal("10"),
            offset_quantity=Decimal("-5"),
        )
