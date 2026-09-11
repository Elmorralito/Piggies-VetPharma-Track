"""FR-3.1 model supplier purchase orders and lines.

Revision ID: 0011_fr31_purchase_orders
Revises: 0010_fr26_feed_batches
Create Date: 2026-09-11 02:10:00.000000

Adds tenant-owned ``supplier``, ``purchase_order``, and ``purchase_order_line``.
POs belong to a supplier and destination site; lines capture item, qty_ordered,
qty_uom, unit_cost, and currency. Header status is not stored — it is derived
from ``confirmed_at`` and receipt facts (FR-3.3). Line cancellation uses
``cancelled_at``.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_fr31_purchase_orders"
down_revision: str | None = "0010_fr26_feed_batches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "supplier",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(trim(code)) > 0", name="code_nonempty"),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="name_nonempty"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_supplier_tenant_tenant_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_supplier"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_supplier_tenant_id_code"),
    )
    op.create_index(
        "ix_supplier_tenant_id_active",
        "supplier",
        ["tenant_id"],
        unique=False,
        postgresql_where=sa.text("is_active"),
    )

    op.create_table(
        "purchase_order",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("destination_site_id", sa.Uuid(), nullable=False),
        sa.Column("po_number", sa.String(length=64), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(trim(po_number)) > 0", name="po_number_nonempty"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_purchase_order_tenant_tenant_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
            name="fk_purchase_order_supplier_tenant_id_supplier_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "destination_site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_purchase_order_site_tenant_id_destination_site_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_purchase_order"),
        sa.UniqueConstraint(
            "tenant_id",
            "po_number",
            name="uq_purchase_order_tenant_id_po_number",
        ),
    )
    op.create_index(
        "ix_purchase_order_tenant_id_supplier_id",
        "purchase_order",
        ["tenant_id", "supplier_id"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_order_tenant_id_destination_site_id",
        "purchase_order",
        ["tenant_id", "destination_site_id"],
        unique=False,
    )

    op.create_table(
        "purchase_order_line",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("qty_ordered", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("qty_uom", sa.String(length=32), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("line_number >= 1", name="line_number_positive"),
        sa.CheckConstraint("qty_ordered > 0", name="qty_ordered_positive"),
        sa.CheckConstraint("char_length(trim(qty_uom)) > 0", name="qty_uom_nonempty"),
        sa.CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),
        sa.CheckConstraint(
            "char_length(currency) = 3 AND currency = upper(currency)",
            name="currency_iso4217",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_order.tenant_id", "purchase_order.id"],
            name="fk_po_line_po_tenant_id_po_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_po_line_item_tenant_id_item_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_purchase_order_line"),
        sa.UniqueConstraint(
            "tenant_id",
            "purchase_order_id",
            "line_number",
            name="uq_po_line_tenant_po_line_number",
        ),
    )
    op.create_index(
        "ix_po_line_tenant_id_purchase_order_id",
        "purchase_order_line",
        ["tenant_id", "purchase_order_id"],
        unique=False,
    )
    op.create_index(
        "ix_po_line_tenant_id_item_id",
        "purchase_order_line",
        ["tenant_id", "item_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_po_line_tenant_id_item_id", table_name="purchase_order_line")
    op.drop_index(
        "ix_po_line_tenant_id_purchase_order_id",
        table_name="purchase_order_line",
    )
    op.drop_table("purchase_order_line")
    op.drop_index(
        "ix_purchase_order_tenant_id_destination_site_id",
        table_name="purchase_order",
    )
    op.drop_index("ix_purchase_order_tenant_id_supplier_id", table_name="purchase_order")
    op.drop_table("purchase_order")
    op.drop_index("ix_supplier_tenant_id_active", table_name="supplier")
    op.drop_table("supplier")
