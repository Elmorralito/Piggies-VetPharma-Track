"""Audited purchase-order metadata corrections (phase 1).

Revision ID: 0099_po_meta_correction
Revises: 0098_procurement_status_visual

Note: revision id must fit alembic_version.version_num varchar(32). An earlier
draft used a 39-character id and failed to stamp; this revision widens
version_num to varchar(64) so future ids are safer, and env.py remaps any
truncated stamp from that draft before upgrade runs.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0099_po_meta_correction"
down_revision: str | None = "0098_procurement_status_visual"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "purchase_order_metadata_correction"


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
    # Prevent recurrence of the 0099 over-long revision-id stamp failure.
    op.execute("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(64)")

    bind = op.get_bind()
    existing = sa.inspect(bind).get_table_names()
    if _TABLE in existing:
        # Partial apply left the table but stamp rolled back / was repaired to 0098.
        return

    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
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
            ["tenant_id", "purchase_order_id"],
            ["purchase_order.tenant_id", "purchase_order.id"],
            name="fk_po_metadata_correction_po",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_po_metadata_correction_actor",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_purchase_order_metadata_correction"),
        sa.CheckConstraint("char_length(trim(reason)) >= 3", name="po_metadata_correction_reason_len"),
        sa.Index(
            "ix_po_metadata_correction_tenant_po_created",
            "tenant_id",
            "purchase_order_id",
            "created_at",
        ),
    )
    _enable_rls(_TABLE)
    op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{_TABLE}" TO piggies_app')


def downgrade() -> None:
    op.drop_table(_TABLE)
    op.execute("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(32)")
