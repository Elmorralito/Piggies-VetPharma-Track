"""Purchase-order status derived from lifecycle and receipt facts (FR-3.3).

Header status is computed from ``confirmed_at`` and per-line received quantities.
The physical model must not store a writable ``status`` column that can drift
from receipt facts (FR-3.1). Over-receipt is detected explicitly and never
silently clamped (DEC-4 remains open for block-vs-exception policy).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

PO_STATUS_DRAFT = "DRAFT"
PO_STATUS_CONFIRMED = "CONFIRMED"
PO_STATUS_PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
PO_STATUS_FULLY_RECEIVED = "FULLY_RECEIVED"

PO_HEADER_STATUSES: frozenset[str] = frozenset(
    {
        PO_STATUS_DRAFT,
        PO_STATUS_CONFIRMED,
        PO_STATUS_PARTIALLY_RECEIVED,
        PO_STATUS_FULLY_RECEIVED,
    }
)

LINE_STATUS_UNRECEIVED = "UNRECEIVED"
LINE_STATUS_PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
LINE_STATUS_FULLY_RECEIVED = "FULLY_RECEIVED"
LINE_STATUS_CANCELLED = "CANCELLED"

PO_LINE_RECEIVING_STATUSES: frozenset[str] = frozenset(
    {
        LINE_STATUS_UNRECEIVED,
        LINE_STATUS_PARTIALLY_RECEIVED,
        LINE_STATUS_FULLY_RECEIVED,
        LINE_STATUS_CANCELLED,
    }
)


@dataclass(frozen=True, slots=True)
class PurchaseOrderLineReceiptView:
    """Facts needed to derive one line's receiving status."""

    qty_ordered: Decimal
    qty_received: Decimal
    cancelled_at: datetime | None = None


def sum_qty_received(receipt_quantities: Iterable[Decimal]) -> Decimal:
    """Sum receipt-fact quantities without clamping against ``qty_ordered``."""
    total = Decimal("0")
    for qty in receipt_quantities:
        if qty <= 0:
            raise ValueError("receipt quantity must be positive")
        total += qty
    return total


def is_over_received(*, qty_ordered: Decimal, qty_received: Decimal) -> bool:
    """True when received quantity exceeds ordered (explicit; never clamped)."""
    if qty_ordered <= 0:
        raise ValueError("qty_ordered must be positive")
    if qty_received < 0:
        raise ValueError("qty_received must be non-negative")
    return qty_received > qty_ordered


def over_receipt_quantity(*, qty_ordered: Decimal, qty_received: Decimal) -> Decimal:
    """Positive excess over ordered quantity, else zero (never negative clamp of received)."""
    if qty_ordered <= 0:
        raise ValueError("qty_ordered must be positive")
    if qty_received < 0:
        raise ValueError("qty_received must be non-negative")
    excess = qty_received - qty_ordered
    return excess if excess > 0 else Decimal("0")


def derive_line_receiving_status(
    *,
    qty_ordered: Decimal,
    qty_received: Decimal,
    cancelled_at: datetime | None = None,
) -> str:
    """Derive line receiving status from ordered vs received facts."""
    if cancelled_at is not None:
        return LINE_STATUS_CANCELLED
    if qty_ordered <= 0:
        raise ValueError("qty_ordered must be positive")
    if qty_received < 0:
        raise ValueError("qty_received must be non-negative")
    if qty_received == 0:
        return LINE_STATUS_UNRECEIVED
    if qty_received < qty_ordered:
        return LINE_STATUS_PARTIALLY_RECEIVED
    return LINE_STATUS_FULLY_RECEIVED


def derive_po_header_status(
    *,
    confirmed_at: datetime | None,
    lines: Iterable[PurchaseOrderLineReceiptView],
) -> str:
    """Derive header status from ``confirmed_at`` and open-line receipt totals.

    Cancelled lines are ignored for receiving progress. Over-received open lines
    count as fully received; excess quantity remains visible via
    ``is_over_received`` / ``over_receipt_quantity`` (DEC-4).
    """
    if confirmed_at is None:
        return PO_STATUS_DRAFT

    open_lines = tuple(line for line in lines if line.cancelled_at is None)
    if not open_lines:
        return PO_STATUS_CONFIRMED

    statuses = tuple(
        derive_line_receiving_status(
            qty_ordered=line.qty_ordered,
            qty_received=line.qty_received,
            cancelled_at=None,
        )
        for line in open_lines
    )
    if all(status == LINE_STATUS_FULLY_RECEIVED for status in statuses):
        return PO_STATUS_FULLY_RECEIVED
    if any(status in (LINE_STATUS_PARTIALLY_RECEIVED, LINE_STATUS_FULLY_RECEIVED) for status in statuses):
        return PO_STATUS_PARTIALLY_RECEIVED
    return PO_STATUS_CONFIRMED
