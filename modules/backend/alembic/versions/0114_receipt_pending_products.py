"""Stage new catalog product proposals from receipt intake until PO approval.

Revision ID: 0114_receipt_pending_products
Revises: 0113_dashboard_deep_analysis_tab
Create Date: 2026-12-09 18:10:00.000000

Operators can confirm and stage new products from unmatched AI-extracted receipt
lines without polluting the catalog. Products and supplier items are materialized
atomically only when an approver confirms the resulting purchase order.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0114_receipt_pending_products"
down_revision: str | None = "0113_dashboard_deep_analysis_tab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "receipt_pending_product"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("receipt_import_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("line_index", sa.Integer(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("item_class", sa.String(length=32), nullable=False),
        sa.Column("base_uom", sa.String(length=32), nullable=False),
        sa.Column("sack_weight", sa.Numeric(18, 6), nullable=True),
        sa.Column("bulk_density", sa.Numeric(18, 6), nullable=True),
        sa.Column("requires_vfd", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("withdrawal_days", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "storage_condition",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'ambient'"),
        ),
        sa.Column("active_ingredient", sa.String(length=128), nullable=True),
        sa.Column("qty_ordered", sa.Numeric(18, 6), nullable=False),
        sa.Column("qty_uom", sa.String(length=32), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 6), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("materialized_product_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("materialized_item_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_receipt_pending_product"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_import_id"],
            ["receipt_import.tenant_id", "receipt_import.id"],
            name="fk_receipt_pending_product_import",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_pending_product_user",
        ),
        sa.CheckConstraint("line_index >= 0", name="ck_receipt_pending_product_line_index_nonneg"),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="ck_receipt_pending_product_name_nonempty"),
        sa.CheckConstraint(
            "item_class IN ('supply', 'feed_ingredient', 'supervised_supply', 'medical_product')",
            name="ck_receipt_pending_product_item_class",
        ),
        sa.CheckConstraint("qty_ordered > 0", name="ck_receipt_pending_product_qty_positive"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_receipt_pending_product_cost_nonneg"),
        sa.CheckConstraint("withdrawal_days >= 0", name="ck_receipt_pending_product_withdrawal_nonneg"),
        sa.CheckConstraint(
            "status IN ('pending', 'materialized', 'cancelled')",
            name="ck_receipt_pending_product_status",
        ),
    )
    op.create_index(
        "ix_receipt_pending_product_tenant_import",
        _TABLE,
        ["tenant_id", "receipt_import_id"],
    )
    op.create_index(
        "uq_receipt_pending_product_active_line",
        _TABLE,
        ["tenant_id", "receipt_import_id", "line_index"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index("uq_receipt_pending_product_active_line", table_name=_TABLE)
    op.drop_index("ix_receipt_pending_product_tenant_import", table_name=_TABLE)
    op.drop_table(_TABLE)
