"""Allow FEFO-split count adjustments (one ledger leg per lot).

Revision ID: 0028_count_adj_legs
Revises: 0027_uq_correction_full_reverse
Create Date: 2026-09-16 13:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_count_adj_legs"
down_revision: str | None = "0027_uq_correction_full_reverse"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(
        "uq_input_txn_tenant_id_source_count_line_id",
        table_name="input_transaction",
    )
    op.create_index(
        "uq_input_txn_tenant_source_count_line_lot_id",
        "input_transaction",
        ["tenant_id", "source_count_line_id", "lot_id"],
        unique=True,
        postgresql_where=sa.text("source_count_line_id IS NOT NULL"),
        sqlite_where=sa.text("source_count_line_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_input_txn_tenant_source_count_line_lot_id",
        table_name="input_transaction",
    )
    op.create_index(
        "uq_input_txn_tenant_id_source_count_line_id",
        "input_transaction",
        ["tenant_id", "source_count_line_id"],
        unique=True,
        postgresql_where=sa.text("source_count_line_id IS NOT NULL"),
        sqlite_where=sa.text("source_count_line_id IS NOT NULL"),
    )
