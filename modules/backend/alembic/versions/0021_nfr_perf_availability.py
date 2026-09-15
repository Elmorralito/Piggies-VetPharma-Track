"""FR-9.3 / NFR-2.x / NFR-3.1 / NFR-6.x — latency indexes, projectors, observability.

Revision ID: 0021_nfr_perf_availability
Revises: 0020_fr91_fr92_reliability
Create Date: 2026-09-15 22:00:00.000000

Adds:
- composite ledger index for stock-on-hand as-of queries (NFR-2.1)
- FEFO lock-order composite on inventory_lot (NFR-2.2)
- projector_checkpoint + read_model_stock_on_hand for outbox projectors (NFR-6.2)
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_nfr_perf_availability"
down_revision: str | None = "0020_fr91_fr92_reliability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_input_txn_tenant_item_bin_occurred_at",
        "input_transaction",
        ["tenant_id", "item_id", "bin_id", "occurred_at"],
    )
    op.create_index(
        "ix_inventory_lot_tenant_item_bin_fefo",
        "inventory_lot",
        ["tenant_id", "item_id", "bin_id", "expiry_date", "received_at", "id"],
    )

    op.create_table(
        "projector_checkpoint",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("projector_name", sa.String(length=64), nullable=False),
        sa.Column("last_outbox_event_id", sa.Uuid(), nullable=True),
        sa.Column("last_event_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_projected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.CheckConstraint(
            "char_length(trim(projector_name)) > 0",
            name="projector_checkpoint_name_nonempty",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "projector_name",
            name="uq_projector_checkpoint_tenant_name",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_projector_checkpoint_tenant_id_name",
        "projector_checkpoint",
        ["tenant_id", "projector_name"],
    )

    op.create_table(
        "read_model_stock_on_hand",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("bin_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("quantity_uom", sa.String(length=32), nullable=True),
        sa.Column("source_outbox_event_id", sa.Uuid(), nullable=True),
        sa.Column("projected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.UniqueConstraint(
            "tenant_id",
            "item_id",
            "bin_id",
            name="uq_read_model_stock_tenant_item_bin",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_read_model_stock_tenant_id_item_id_bin_id",
        "read_model_stock_on_hand",
        ["tenant_id", "item_id", "bin_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_read_model_stock_tenant_id_item_id_bin_id",
        table_name="read_model_stock_on_hand",
    )
    op.drop_table("read_model_stock_on_hand")
    op.drop_index(
        "ix_projector_checkpoint_tenant_id_name",
        table_name="projector_checkpoint",
    )
    op.drop_table("projector_checkpoint")
    op.drop_index("ix_inventory_lot_tenant_item_bin_fefo", table_name="inventory_lot")
    op.drop_index("ix_input_txn_tenant_item_bin_occurred_at", table_name="input_transaction")
