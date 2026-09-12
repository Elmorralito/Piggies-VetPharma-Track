"""FR-6.1 / FR-6.4 physical counts and audited count adjustments.

Revision ID: 0016_fr61_fr64_inventory_counts
Revises: 0015_fr51_stock_transfers
Create Date: 2026-09-11 20:00:00.000000

Adds ``inventory_count`` / ``inventory_count_line`` with open→closed status,
expected_qty snapshotted only at close, and ledger audit columns for
count-sourced adjustments (reason, approver, source count line).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_fr61_fr64_inventory_counts"
down_revision: str | None = "0015_fr51_stock_transfers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inventory_count",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("bin_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_inventory_count_bin_tenant_id_bin_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_inventory_count_actor_tenant_id_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "closed_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_inventory_count_closed_by_tenant_id_user_id",
        ),
        sa.CheckConstraint(
            "status IN ('closed', 'open')",
            name="inventory_count_status_known",
        ),
        sa.CheckConstraint(
            "("
            "  (status = 'open'"
            "   AND closed_at IS NULL"
            "   AND closed_by_user_id IS NULL)"
            "  OR (status = 'closed'"
            "   AND closed_at IS NOT NULL)"
            ")",
            name="inventory_count_status_close_consistency",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_inventory_count_tenant_id_status",
        "inventory_count",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_inventory_count_tenant_id_bin_id",
        "inventory_count",
        ["tenant_id", "bin_id"],
    )

    op.create_table(
        "inventory_count_line",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("count_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("counted_qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("expected_qty", sa.Numeric(18, 6), nullable=True),
        sa.Column("quantity_uom", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "count_id"],
            ["inventory_count.tenant_id", "inventory_count.id"],
            name="fk_inventory_count_line_count_tenant_id_count_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_inventory_count_line_item_tenant_id_item_id",
        ),
        sa.CheckConstraint(
            "counted_qty >= 0",
            name="inventory_count_line_counted_qty_nonnegative",
        ),
        sa.CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="inventory_count_line_quantity_uom_nonempty",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "count_id",
            "item_id",
            name="uq_inventory_count_line_tenant_count_item",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_inventory_count_line_tenant_id_count_id",
        "inventory_count_line",
        ["tenant_id", "count_id"],
    )
    op.create_index(
        "ix_inventory_count_line_tenant_id_item_id",
        "inventory_count_line",
        ["tenant_id", "item_id"],
    )

    # FR-6.4 audit columns on the append-only ledger for count-sourced adjustments.
    op.add_column(
        "input_transaction",
        sa.Column("reason_code", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "input_transaction",
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "input_transaction",
        sa.Column("source_count_line_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_input_txn_approved_by_tenant_id_user_id",
        "input_transaction",
        "app_user",
        ["tenant_id", "approved_by_user_id"],
        ["tenant_id", "id"],
    )
    op.create_foreign_key(
        "fk_input_txn_source_count_line_tenant_id_line_id",
        "input_transaction",
        "inventory_count_line",
        ["tenant_id", "source_count_line_id"],
        ["tenant_id", "id"],
    )
    op.create_index(
        "ix_input_txn_tenant_id_source_count_line_id",
        "input_transaction",
        ["tenant_id", "source_count_line_id"],
    )
    # At most one adjustment per count line.
    op.create_index(
        "uq_input_txn_tenant_id_source_count_line_id",
        "input_transaction",
        ["tenant_id", "source_count_line_id"],
        unique=True,
        postgresql_where=sa.text("source_count_line_id IS NOT NULL"),
        sqlite_where=sa.text("source_count_line_id IS NOT NULL"),
    )
    op.create_check_constraint(
        "count_adjustment_audit_required",
        "input_transaction",
        "("
        "  source_count_line_id IS NULL"
        "  OR ("
        "    movement_type = 'adjustment'"
        "    AND reason_code IS NOT NULL"
        "    AND char_length(trim(reason_code)) > 0"
        "    AND approved_by_user_id IS NOT NULL"
        "    AND actor_user_id IS NOT NULL"
        "  )"
        ")",
    )


def downgrade() -> None:
    op.drop_constraint("count_adjustment_audit_required", "input_transaction", type_="check")
    op.drop_index(
        "uq_input_txn_tenant_id_source_count_line_id",
        table_name="input_transaction",
    )
    op.drop_index(
        "ix_input_txn_tenant_id_source_count_line_id",
        table_name="input_transaction",
    )
    op.drop_constraint(
        "fk_input_txn_source_count_line_tenant_id_line_id",
        "input_transaction",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_input_txn_approved_by_tenant_id_user_id",
        "input_transaction",
        type_="foreignkey",
    )
    op.drop_column("input_transaction", "source_count_line_id")
    op.drop_column("input_transaction", "approved_by_user_id")
    op.drop_column("input_transaction", "reason_code")

    op.drop_index("ix_inventory_count_line_tenant_id_item_id", table_name="inventory_count_line")
    op.drop_index("ix_inventory_count_line_tenant_id_count_id", table_name="inventory_count_line")
    op.drop_table("inventory_count_line")

    op.drop_index("ix_inventory_count_tenant_id_bin_id", table_name="inventory_count")
    op.drop_index("ix_inventory_count_tenant_id_status", table_name="inventory_count")
    op.drop_table("inventory_count")
