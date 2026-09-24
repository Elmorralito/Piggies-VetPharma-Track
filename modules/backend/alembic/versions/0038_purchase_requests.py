"""Purchase requests: worker need lines without supplier/price.

Revision ID: 0038_purchase_requests
Revises: 0037_site_country_code
Create Date: 2026-09-24 03:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038_purchase_requests"
down_revision: str | None = "0037_site_country_code"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "purchase_request",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("destination_site_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("note", sa.String(length=512), nullable=True),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("converted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("converted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('approved', 'cancelled', 'converted', 'draft', 'rejected')",
            name="purchase_request_status_known",
        ),
        sa.CheckConstraint("version >= 1", name="purchase_request_version_positive"),
        sa.CheckConstraint(
            "note IS NULL OR char_length(trim(note)) > 0",
            name="purchase_request_note_nonempty",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "destination_site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_purchase_request_site",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "requested_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_requested_by",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "decided_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_decided_by",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "cancelled_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_cancelled_by",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "converted_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_converted_by",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_purchase_request_tenant_id_status",
        "purchase_request",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_purchase_request_tenant_id_destination_site_id",
        "purchase_request",
        ["tenant_id", "destination_site_id"],
    )

    op.create_table(
        "purchase_request_line",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("purchase_request_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("qty_requested", sa.Numeric(18, 6), nullable=False),
        sa.Column("qty_uom", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("line_number >= 1", name="purchase_request_line_number_positive"),
        sa.CheckConstraint("qty_requested > 0", name="purchase_request_qty_positive"),
        sa.CheckConstraint(
            "char_length(trim(qty_uom)) > 0",
            name="purchase_request_qty_uom_nonempty",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_request_id"],
            ["purchase_request.tenant_id", "purchase_request.id"],
            name="fk_purchase_request_line_request",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_purchase_request_line_item",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint(
            "tenant_id",
            "purchase_request_id",
            "line_number",
            name="uq_purchase_request_line_number",
        ),
    )
    op.create_index(
        "ix_purchase_request_line_request",
        "purchase_request_line",
        ["tenant_id", "purchase_request_id"],
    )

    op.add_column(
        "purchase_order",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "purchase_order",
        sa.Column("purchase_request_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_purchase_order_purchase_request",
        "purchase_order",
        "purchase_request",
        ["tenant_id", "purchase_request_id"],
        ["tenant_id", "id"],
    )
    op.create_index(
        "ix_purchase_order_purchase_request_id",
        "purchase_order",
        ["tenant_id", "purchase_request_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_purchase_order_purchase_request_id", table_name="purchase_order")
    op.drop_constraint("fk_purchase_order_purchase_request", "purchase_order", type_="foreignkey")
    op.drop_column("purchase_order", "purchase_request_id")
    op.drop_column("purchase_order", "cancelled_at")
    op.drop_index("ix_purchase_request_line_request", table_name="purchase_request_line")
    op.drop_table("purchase_request_line")
    op.drop_index("ix_purchase_request_tenant_id_destination_site_id", table_name="purchase_request")
    op.drop_index("ix_purchase_request_tenant_id_status", table_name="purchase_request")
    op.drop_table("purchase_request")
