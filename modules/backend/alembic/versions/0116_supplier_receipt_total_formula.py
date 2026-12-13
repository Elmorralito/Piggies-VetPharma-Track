"""Store per-supplier receipt total calculation signs.

Revision ID: 0116_supplier_receipt_total_formula
Revises: 0115_inventory_item_iva_percent
Create Date: 2026-12-12 18:45:00.000000

Default formula: ``total = Subtotal - total_discount_value - retention + total_IVA``
(``receipt_discount_sign = -1``, ``receipt_retention_sign = -1``, ``receipt_iva_sign = 1``).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0116_supplier_receipt_total_formula"
down_revision: str | None = "0115_inventory_item_iva_percent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "supplier"
_COLUMNS: tuple[tuple[str, int, str], ...] = (
    ("receipt_discount_sign", -1, "receipt_discount_sign_valid"),
    ("receipt_retention_sign", -1, "receipt_retention_sign_valid"),
    ("receipt_iva_sign", 1, "receipt_iva_sign_valid"),
)


def upgrade() -> None:
    for col, default, check_name in _COLUMNS:
        op.add_column(
            _TABLE,
            sa.Column(col, sa.SmallInteger(), nullable=False, server_default=sa.text(str(default))),
        )
        op.create_check_constraint(check_name, _TABLE, f"{col} IN (-1, 0, 1)")


def downgrade() -> None:
    for col, _default, check_name in reversed(_COLUMNS):
        op.drop_constraint(check_name, _TABLE, type_="check")
        op.drop_column(_TABLE, col)
