"""Derived count variance (FR-6.1) — never independently editable."""

from __future__ import annotations

from decimal import Decimal


def derive_variance(*, counted_qty: Decimal, expected_qty: Decimal) -> Decimal:
    """Return counted − expected. Callers must supply the close-time snapshot."""
    return counted_qty - expected_qty
