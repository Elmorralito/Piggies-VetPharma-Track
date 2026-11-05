"""Store receipt IVA, retention, and other deduction percents.

Revision ID: 0079_receipt_tax_rates
Revises: 0078_procurement_part_flags
Create Date: 2026-11-05 17:00:00.000000

Defaults match a typical Colombian IVA of 19% and no withholding until an admin sets one.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0079_receipt_tax_rates"
down_revision: str | None = "0078_procurement_part_flags"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column("receipt_iva_rate_percent", sa.Numeric(8, 4), nullable=False, server_default=sa.text("19")),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "receipt_retention_rate_percent",
            sa.Numeric(8, 4),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "receipt_other_deduction_rate_percent",
            sa.Numeric(8, 4),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "receipt_other_deduction_rate_percent")
    op.drop_column("tenant", "receipt_retention_rate_percent")
    op.drop_column("tenant", "receipt_iva_rate_percent")
