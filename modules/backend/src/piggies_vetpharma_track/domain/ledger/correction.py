"""Linked offsetting corrections for the append-only ledger (FR-4.3)."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.domain.ledger.errors import (
    CorrectionQuantityMismatchError,
    LinkedCorrectionRequiredError,
)


def assert_linked_correction(
    *,
    corrects_transaction_id: UUID | None,
    original_quantity: Decimal,
    offset_quantity: Decimal,
) -> None:
    """Require a linked full reverse: offset == -original and a parent id."""
    if corrects_transaction_id is None:
        raise LinkedCorrectionRequiredError()
    expected = -original_quantity
    if offset_quantity != expected:
        raise CorrectionQuantityMismatchError(
            details={
                "original_quantity": str(original_quantity),
                "offset_quantity": str(offset_quantity),
                "expected_offset": str(expected),
            },
        )
