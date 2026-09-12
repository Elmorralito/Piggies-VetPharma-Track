"""FR-7.1–FR-7.4 stock policies and replenishment requests.

Revision ID: 0018_fr71_fr74_replenishment
Revises: 0017_fr63_count_immutability
Create Date: 2026-09-11 22:30:00.000000

Adds ``stock_policy`` (demand / lead-time / safety-stock inputs only — no
writable reorder-point column) and ``replenishment_request`` with draft →
approved|rejected → dispatched status, optimistic ``version``, and a partial
unique index so at most one open draft exists per policy.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_fr71_fr74_replenishment"
down_revision: str | None = "0017_fr63_count_immutability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stock_policy",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("bin_id", sa.Uuid(), nullable=False),
        sa.Column("average_daily_demand", sa.Numeric(18, 6), nullable=False),
        sa.Column("lead_time_days", sa.Numeric(18, 6), nullable=False),
        sa.Column("safety_stock", sa.Numeric(18, 6), nullable=False),
        sa.Column("quantity_uom", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_stock_policy_item_tenant_id_item_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_stock_policy_bin_tenant_id_bin_id",
        ),
        sa.CheckConstraint(
            "average_daily_demand >= 0",
            name="stock_policy_average_daily_demand_nonnegative",
        ),
        sa.CheckConstraint(
            "lead_time_days >= 0",
            name="stock_policy_lead_time_days_nonnegative",
        ),
        sa.CheckConstraint(
            "safety_stock >= 0",
            name="stock_policy_safety_stock_nonnegative",
        ),
        sa.CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="stock_policy_quantity_uom_nonempty",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "item_id",
            "bin_id",
            name="uq_stock_policy_tenant_item_bin",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_stock_policy_tenant_id_bin_id",
        "stock_policy",
        ["tenant_id", "bin_id"],
    )
    op.create_index(
        "ix_stock_policy_tenant_id_item_id",
        "stock_policy",
        ["tenant_id", "item_id"],
    )
    op.create_index(
        "ix_stock_policy_tenant_id_is_active",
        "stock_policy",
        ["tenant_id", "is_active"],
    )

    op.create_table(
        "replenishment_request",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("stock_policy_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("suggested_qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("quantity_uom", sa.String(length=32), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "stock_policy_id"],
            ["stock_policy.tenant_id", "stock_policy.id"],
            name="fk_replenishment_request_policy_tenant_id_policy_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "decided_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_replenishment_request_decided_by_tenant_id_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "dispatched_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_replenishment_request_dispatched_by_tenant_id_user_id",
        ),
        sa.CheckConstraint(
            "status IN ('approved', 'dispatched', 'draft', 'rejected')",
            name="replenishment_request_status_known",
        ),
        sa.CheckConstraint(
            "version >= 1",
            name="replenishment_request_version_positive",
        ),
        sa.CheckConstraint(
            "suggested_qty >= 0",
            name="replenishment_request_suggested_qty_nonnegative",
        ),
        sa.CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="replenishment_request_quantity_uom_nonempty",
        ),
        sa.CheckConstraint(
            "("
            "  (status = 'draft'"
            "   AND decided_at IS NULL"
            "   AND decided_by_user_id IS NULL"
            "   AND dispatched_at IS NULL"
            "   AND dispatched_by_user_id IS NULL)"
            "  OR (status = 'approved'"
            "   AND decided_at IS NOT NULL"
            "   AND decided_by_user_id IS NOT NULL"
            "   AND dispatched_at IS NULL"
            "   AND dispatched_by_user_id IS NULL)"
            "  OR (status = 'rejected'"
            "   AND decided_at IS NOT NULL"
            "   AND decided_by_user_id IS NOT NULL"
            "   AND dispatched_at IS NULL"
            "   AND dispatched_by_user_id IS NULL)"
            "  OR (status = 'dispatched'"
            "   AND decided_at IS NOT NULL"
            "   AND decided_by_user_id IS NOT NULL"
            "   AND dispatched_at IS NOT NULL"
            "   AND dispatched_by_user_id IS NOT NULL)"
            ")",
            name="replenishment_request_status_field_consistency",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_replenishment_request_tenant_id_status",
        "replenishment_request",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_replenishment_request_tenant_id_stock_policy_id",
        "replenishment_request",
        ["tenant_id", "stock_policy_id"],
    )
    # At most one open draft per stock policy (FR-7.4 dedupe).
    op.create_index(
        "uq_replenishment_request_tenant_policy_draft",
        "replenishment_request",
        ["tenant_id", "stock_policy_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
        sqlite_where=sa.text("status = 'draft'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_replenishment_request_tenant_policy_draft",
        table_name="replenishment_request",
    )
    op.drop_index(
        "ix_replenishment_request_tenant_id_stock_policy_id",
        table_name="replenishment_request",
    )
    op.drop_index(
        "ix_replenishment_request_tenant_id_status",
        table_name="replenishment_request",
    )
    op.drop_table("replenishment_request")

    op.drop_index("ix_stock_policy_tenant_id_is_active", table_name="stock_policy")
    op.drop_index("ix_stock_policy_tenant_id_item_id", table_name="stock_policy")
    op.drop_index("ix_stock_policy_tenant_id_bin_id", table_name="stock_policy")
    op.drop_table("stock_policy")
