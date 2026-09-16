"""Partial unique index: one FR-4.3 full reverse per original ledger row.

Count-line variance links also store ``corrects_transaction_id`` but are not
full reverses; they are identified by ``source_count_line_id`` and must not
compete with FR-4.3 uniqueness.

Revision ID: 0027_uq_correction_full_reverse
Revises: 0026_outbox_xfer_idx
Create Date: 2026-09-16 13:10:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027_uq_correction_full_reverse"
down_revision: str | None = "0026_outbox_xfer_idx"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WHERE = sa.text("corrects_transaction_id IS NOT NULL AND source_count_line_id IS NULL")


def upgrade() -> None:
    op.drop_index(
        "uq_input_txn_tenant_id_corrects_transaction_id",
        table_name="input_transaction",
    )
    op.create_index(
        "uq_input_txn_tenant_id_corrects_transaction_id",
        "input_transaction",
        ["tenant_id", "corrects_transaction_id"],
        unique=True,
        postgresql_where=_WHERE,
        sqlite_where=_WHERE,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_input_txn_tenant_id_corrects_transaction_id",
        table_name="input_transaction",
    )
    op.create_index(
        "uq_input_txn_tenant_id_corrects_transaction_id",
        "input_transaction",
        ["tenant_id", "corrects_transaction_id"],
        unique=True,
        postgresql_where=sa.text("corrects_transaction_id IS NOT NULL"),
        sqlite_where=sa.text("corrects_transaction_id IS NOT NULL"),
    )
