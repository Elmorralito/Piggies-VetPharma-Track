"""Track the last change on reference products and supplier items.

Revision ID: 0080_catalog_updated_at
Revises: 0079_receipt_tax_rates
Create Date: 2026-11-05 18:20:00.000000

Nullable on purpose: rows never edited keep NULL and clients fall back to created_at.
reference_product already had updated_at from 0036; only inventory_item needs a new column.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0080_catalog_updated_at"
down_revision: str | None = "0079_receipt_tax_rates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "inventory_item",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column(
        "reference_product",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
        server_default=None,
    )
    op.execute(
        """
        UPDATE reference_product
        SET updated_at = NULL
        WHERE updated_at IS NOT DISTINCT FROM created_at
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE reference_product
        SET updated_at = created_at
        WHERE updated_at IS NULL
        """
    )
    op.alter_column(
        "reference_product",
        "updated_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
    )
    op.drop_column("inventory_item", "updated_at")
