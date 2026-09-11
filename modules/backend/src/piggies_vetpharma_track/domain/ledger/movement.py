"""Signed inventory ledger movement vocabulary (FR-4.3 / FR-3.2).

Quantity convention: positive stock-in, negative stock-out (invariant 3).
Balances are never stored — they are derived from these facts (FR-4.1).
"""

from __future__ import annotations

from decimal import Decimal

MOVEMENT_TYPE_RECEIPT = "receipt"
MOVEMENT_TYPE_CONSUMPTION = "consumption"
MOVEMENT_TYPE_WASTE = "waste"
MOVEMENT_TYPE_TRANSFER_IN = "transfer_in"
MOVEMENT_TYPE_TRANSFER_OUT = "transfer_out"
MOVEMENT_TYPE_ADJUSTMENT = "adjustment"

MOVEMENT_TYPES: frozenset[str] = frozenset(
    {
        MOVEMENT_TYPE_RECEIPT,
        MOVEMENT_TYPE_CONSUMPTION,
        MOVEMENT_TYPE_WASTE,
        MOVEMENT_TYPE_TRANSFER_IN,
        MOVEMENT_TYPE_TRANSFER_OUT,
        MOVEMENT_TYPE_ADJUSTMENT,
    }
)

# Stock-in types must use positive quantities; stock-out types negative.
STOCK_IN_MOVEMENT_TYPES: frozenset[str] = frozenset({MOVEMENT_TYPE_RECEIPT, MOVEMENT_TYPE_TRANSFER_IN})
STOCK_OUT_MOVEMENT_TYPES: frozenset[str] = frozenset(
    {MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_WASTE, MOVEMENT_TYPE_TRANSFER_OUT}
)


def assert_signed_quantity_for_movement(*, movement_type: str, quantity: Decimal) -> None:
    """Enforce the signed-quantity convention for a movement type."""
    if movement_type not in MOVEMENT_TYPES:
        raise ValueError(f"unknown movement_type: {movement_type}")
    if movement_type in STOCK_IN_MOVEMENT_TYPES and quantity <= 0:
        raise ValueError(f"{movement_type} quantity must be positive")
    if movement_type in STOCK_OUT_MOVEMENT_TYPES and quantity >= 0:
        raise ValueError(f"{movement_type} quantity must be negative")
    if movement_type == MOVEMENT_TYPE_ADJUSTMENT and quantity == 0:
        raise ValueError("adjustment quantity must be non-zero")
