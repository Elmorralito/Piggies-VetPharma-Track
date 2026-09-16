"""Domain unit tests for PO receipt status derivation (FR-3.3)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from piggies_vetpharma_track.domain.procurement import (
    LINE_STATUS_CANCELLED,
    LINE_STATUS_FULLY_RECEIVED,
    LINE_STATUS_OVER_RECEIVED,
    LINE_STATUS_PARTIALLY_RECEIVED,
    LINE_STATUS_UNRECEIVED,
    PO_STATUS_CONFIRMED,
    PO_STATUS_DRAFT,
    PO_STATUS_FULLY_RECEIVED,
    PO_STATUS_PARTIALLY_RECEIVED,
    PurchaseOrderLineReceiptView,
    derive_line_receiving_status,
    derive_po_header_status,
    is_over_received,
    over_receipt_quantity,
    sum_qty_received,
)


def test_sum_qty_received_aggregates_partial_receipts() -> None:
    total = sum_qty_received((Decimal("40"), Decimal("35"), Decimal("25")))
    assert total == Decimal("100")


def test_sum_qty_received_rejects_non_positive() -> None:
    with pytest.raises(ValueError):
        sum_qty_received((Decimal("10"), Decimal("0")))


def test_over_receipt_is_explicit_never_clamped() -> None:
    ordered = Decimal("100")
    received = Decimal("125")
    assert is_over_received(qty_ordered=ordered, qty_received=received) is True
    assert over_receipt_quantity(qty_ordered=ordered, qty_received=received) == Decimal("25")
    # Received total is preserved — derivation does not clamp to ordered.
    assert sum_qty_received((Decimal("100"), Decimal("25"))) == received


def test_derive_line_receiving_status_from_facts() -> None:
    assert derive_line_receiving_status(qty_ordered=Decimal("100"), qty_received=Decimal("0")) == LINE_STATUS_UNRECEIVED
    assert (
        derive_line_receiving_status(qty_ordered=Decimal("100"), qty_received=Decimal("40"))
        == LINE_STATUS_PARTIALLY_RECEIVED
    )
    assert (
        derive_line_receiving_status(qty_ordered=Decimal("100"), qty_received=Decimal("100"))
        == LINE_STATUS_FULLY_RECEIVED
    )
    assert (
        derive_line_receiving_status(qty_ordered=Decimal("100"), qty_received=Decimal("150"))
        == LINE_STATUS_OVER_RECEIVED
    )
    assert (
        derive_line_receiving_status(
            qty_ordered=Decimal("100"),
            qty_received=Decimal("0"),
            cancelled_at=datetime(2026, 9, 11, tzinfo=UTC),
        )
        == LINE_STATUS_CANCELLED
    )


def test_derive_po_header_status_partial_and_full() -> None:
    confirmed = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    assert derive_po_header_status(confirmed_at=None, lines=()) == PO_STATUS_DRAFT
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100"),
                    qty_received=Decimal("0"),
                ),
            ),
        )
        == PO_STATUS_CONFIRMED
    )
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100"),
                    qty_received=Decimal("40"),
                ),
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("50"),
                    qty_received=Decimal("0"),
                ),
            ),
        )
        == PO_STATUS_PARTIALLY_RECEIVED
    )
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100"),
                    qty_received=Decimal("100"),
                ),
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("50"),
                    qty_received=Decimal("50"),
                ),
            ),
        )
        == PO_STATUS_FULLY_RECEIVED
    )
    # One line fully received, another open → still partial.
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100"),
                    qty_received=Decimal("100"),
                ),
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("50"),
                    qty_received=Decimal("0"),
                ),
            ),
        )
        == PO_STATUS_PARTIALLY_RECEIVED
    )


def test_over_received_line_counts_as_complete_for_header_dec4() -> None:
    confirmed = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100"),
                    qty_received=Decimal("125"),
                ),
            ),
        )
        == PO_STATUS_FULLY_RECEIVED
    )
    assert (
        derive_line_receiving_status(qty_ordered=Decimal("100"), qty_received=Decimal("125"))
        == LINE_STATUS_OVER_RECEIVED
    )


def test_cancelled_lines_excluded_from_header_progress() -> None:
    confirmed = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    cancelled = datetime(2026, 9, 11, 13, 0, tzinfo=UTC)
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100"),
                    qty_received=Decimal("100"),
                ),
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("50"),
                    qty_received=Decimal("0"),
                    cancelled_at=cancelled,
                ),
            ),
        )
        == PO_STATUS_FULLY_RECEIVED
    )
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("50"),
                    qty_received=Decimal("0"),
                    cancelled_at=cancelled,
                ),
            ),
        )
        == PO_STATUS_CONFIRMED
    )
