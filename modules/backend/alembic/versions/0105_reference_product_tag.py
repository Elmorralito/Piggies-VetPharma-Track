"""Reference product tags for catalog filter/search.

Revision ID: 0105_reference_product_tag
Revises: 0104_bi_superset_views_and_ai_snapshots
Create Date: 2026-11-21 16:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0105_reference_product_tag"
down_revision: str | None = "0104_bi_superset_views_and_ai_snapshots"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "reference_product_tag"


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
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("reference_product_id", sa.Uuid(), nullable=False),
        sa.Column("tag", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reference_product_id"],
            ["reference_product.tenant_id", "reference_product.id"],
            name="fk_reference_product_tag_product",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "reference_product_id",
            "tag",
            name="pk_reference_product_tag",
        ),
        sa.CheckConstraint(
            "char_length(btrim(tag)) > 0 AND tag = lower(btrim(tag)) AND tag !~ '[[:space:]]{2,}'",
            name="ck_reference_product_tag_normalized",
        ),
    )
    op.create_index(
        "ix_reference_product_tag_tenant_tag",
        _TABLE,
        ["tenant_id", "tag"],
    )
    _enable_rls(_TABLE)


def downgrade() -> None:
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.drop_index("ix_reference_product_tag_tenant_tag", table_name=_TABLE)
    op.drop_table(_TABLE)
