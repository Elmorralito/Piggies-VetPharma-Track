"""Track the last change on reference products and supplier items.

Revision ID: 0080_catalog_updated_at
Revises: 0079_receipt_tax_rates
Create Date: 2026-11-05 18:20:00.000000

Nullable on purpose: rows never edited keep NULL and clients fall back to created_at.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0080_catalog_updated_at"
down_revision: str | None = "0079_receipt_tax_rates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("reference_product", "inventory_item")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(table, sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.drop_column(table, "updated_at")
