"""NFR-1.1 — CI gate: no writable stock-balance column may compete with the ledger."""

from __future__ import annotations

from sqlalchemy import inspect
from sqlalchemy.engine import Engine

FORBIDDEN_BALANCE_COLUMNS = frozenset(
    {
        "quantity_on_hand",
        "qty_on_hand",
        "remaining_qty",
        "balance",
        "stock_balance",
        "on_hand",
        "stock_on_hand",
    }
)

# Core tables that must never store a mutable on-hand / remaining quantity.
GATED_TABLES = frozenset(
    {
        "inventory_lot",
        "input_transaction",
        "bin",
        "inventory_item",
        "stock_transfer",
        "inventory_count",
        "inventory_count_line",
        "purchase_order",
        "purchase_order_line",
        "purchase_order_line_receipt",
        "stock_policy",
        "replenishment_request",
        "feed_batch",
    }
)


def test_core_tables_have_no_writable_balance_columns(db_engine: Engine) -> None:
    """Fail CI if a remaining_qty / stock_on_hand (or alias) column is added to core tables."""
    inspector = inspect(db_engine)
    present = set(inspector.get_table_names())
    missing = sorted(GATED_TABLES - present)
    assert missing == [], f"expected gated tables missing from schema: {missing}"

    offenders: list[str] = []
    for table in sorted(GATED_TABLES):
        columns = {col["name"] for col in inspector.get_columns(table)}
        bad = sorted(columns & FORBIDDEN_BALANCE_COLUMNS)
        for name in bad:
            offenders.append(f"{table}.{name}")
    assert offenders == [], f"writable balance columns forbidden (NFR-1.1): {offenders}"
