"""Partial unique index: one correction per original ledger row.

Revision ID: 0025_uq_correction
Revises: 0024_nfr71_correlation_metadata
Create Date: 2026-09-16 11:45:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_uq_correction"
down_revision: str | None = "0024_nfr71_correlation_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_input_txn_tenant_id_corrects_transaction_id",
        "input_transaction",
        ["tenant_id", "corrects_transaction_id"],
        unique=True,
        postgresql_where=sa.text("corrects_transaction_id IS NOT NULL"),
        sqlite_where=sa.text("corrects_transaction_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_input_txn_tenant_id_corrects_transaction_id",
        table_name="input_transaction",
    )
