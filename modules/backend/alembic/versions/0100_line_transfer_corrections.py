"""PO line + initiated-transfer audited corrections (phase 2).

Revision ID: 0100_line_transfer_corrections
Revises: 0099_po_meta_correction
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0100_line_transfer_corrections"
down_revision: str | None = "0099_po_meta_correction"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enable_rls(table: str) -> None:
    op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{table}"
        FOR ALL
        TO piggies_app
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def upgrade() -> None:
    op.create_table(
        "purchase_order_line_metadata_correction",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("purchase_order_line_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("fields_changed", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("before_values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after_values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_line.tenant_id", "purchase_order_line.id"],
            name="fk_po_line_metadata_correction_line",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_po_line_metadata_correction_actor",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_purchase_order_line_metadata_correction"),
        sa.CheckConstraint(
            "char_length(trim(reason)) >= 3",
            name="po_line_metadata_correction_reason_len",
        ),
        sa.Index(
            "ix_po_line_metadata_correction_tenant_line",
            "tenant_id",
            "purchase_order_line_id",
            "created_at",
        ),
    )
    _enable_rls("purchase_order_line_metadata_correction")
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON "purchase_order_line_metadata_correction" TO piggies_app')

    op.create_table(
        "stock_transfer_metadata_correction",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("stock_transfer_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("fields_changed", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("before_values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after_values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "stock_transfer_id"],
            ["stock_transfer.tenant_id", "stock_transfer.id"],
            name="fk_stock_transfer_metadata_correction_xfer",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_stock_transfer_metadata_correction_actor",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_stock_transfer_metadata_correction"),
        sa.CheckConstraint(
            "char_length(trim(reason)) >= 3",
            name="stock_transfer_metadata_correction_reason_len",
        ),
        sa.Index(
            "ix_stock_transfer_metadata_correction_tenant_xfer",
            "tenant_id",
            "stock_transfer_id",
            "created_at",
        ),
    )
    _enable_rls("stock_transfer_metadata_correction")
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON "stock_transfer_metadata_correction" TO piggies_app')


def downgrade() -> None:
    op.drop_table("stock_transfer_metadata_correction")
    op.drop_table("purchase_order_line_metadata_correction")
