"""Store the IVA rate on each supplier item.

Revision ID: 0115_inventory_item_iva_percent
Revises: 0114_receipt_pending_products
Create Date: 2026-12-11 10:00:00.000000

A supplier item keeps the IVA percent the supplier prints for it, learned from receipts
when the item is registered. Discounts are not stored here: they vary per receipt.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0115_inventory_item_iva_percent"
down_revision: str | None = "0114_receipt_pending_products"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "inventory_item"
_CHECK = "iva_percent_range"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("iva_percent", sa.Numeric(5, 2), nullable=True))
    op.create_check_constraint(
        _CHECK,
        _TABLE,
        "iva_percent IS NULL OR (iva_percent >= 0 AND iva_percent <= 100)",
    )


def downgrade() -> None:
    op.drop_constraint(_CHECK, _TABLE, type_="check")
    op.drop_column(_TABLE, "iva_percent")
