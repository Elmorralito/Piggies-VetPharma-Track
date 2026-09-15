"""Drop redundant indexes superseded by composites / unique constraints.

Revision ID: 0022_drop_redundant_indexes
Revises: 0021_nfr_perf_availability
Create Date: 2026-09-15 23:30:00.000000

- ``ix_input_txn_tenant_id_item_id_bin_id`` is a prefix of
  ``ix_input_txn_tenant_item_bin_occurred_at``
- projector / read-model secondary indexes duplicate unique constraints
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0022_drop_redundant_indexes"
down_revision: str | None = "0021_nfr_perf_availability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_input_txn_tenant_id_item_id_bin_id", table_name="input_transaction")
    op.drop_index("ix_projector_checkpoint_tenant_id_name", table_name="projector_checkpoint")
    op.drop_index(
        "ix_read_model_stock_tenant_id_item_id_bin_id",
        table_name="read_model_stock_on_hand",
    )


def downgrade() -> None:
    op.create_index(
        "ix_read_model_stock_tenant_id_item_id_bin_id",
        "read_model_stock_on_hand",
        ["tenant_id", "item_id", "bin_id"],
    )
    op.create_index(
        "ix_projector_checkpoint_tenant_id_name",
        "projector_checkpoint",
        ["tenant_id", "projector_name"],
    )
    op.create_index(
        "ix_input_txn_tenant_id_item_id_bin_id",
        "input_transaction",
        ["tenant_id", "item_id", "bin_id"],
    )
