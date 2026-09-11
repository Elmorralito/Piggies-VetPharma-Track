"""Derive stock exclusively from signed ledger quantities (FR-4.1)."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal


def derive_stock_on_hand(quantities: Iterable[Decimal]) -> Decimal:
    """Return on-hand stock as the sum of signed movement quantities.

    There is no writable balance — callers pass facts from ``input_transaction``.
    """
    total = Decimal("0")
    for quantity in quantities:
        total += quantity
    return total
