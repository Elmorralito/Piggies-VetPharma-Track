"""Partial covering index for the Insights lot cost.

Revision ID: 0085_receipt_lot_cost_index
Revises: 0084_override_tenant_level
Create Date: 2026-11-06 10:30:00.000000

Insights prices consumption, waste, and stock at each lot's receipt cost. Without this
index that lookup reads every ledger leg of the tenant to find the receipts; with it the
lookup is an index-only scan over receipt legs. Downgrade drops the index.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0085_receipt_lot_cost_index"
down_revision: str | None = "0084_override_tenant_level"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX = "ix_input_txn_receipt_lot_cost"


def upgrade() -> None:
    """Index receipt legs by lot, carrying the columns the cost needs."""
    op.create_index(
        _INDEX,
        "input_transaction",
        ["tenant_id", "lot_id"],
        postgresql_include=["quantity", "unit_cost", "currency"],
        postgresql_where=sa.text("movement_type = 'receipt'"),
    )


def downgrade() -> None:
    """Drop the lot-cost index."""
    op.drop_index(_INDEX, table_name="input_transaction")
