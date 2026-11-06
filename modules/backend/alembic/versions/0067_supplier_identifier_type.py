"""Configurable supplier identification-number types.

Revision ID: 0067_supplier_identifier_type
Revises: 0066_supplier_industry
Create Date: 2026-10-30 16:40:00.000000

Each tenant defines the kinds of identification number it uses (NIT, RUC,
and so on). A supplier may optionally point at one of those types.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0067_supplier_identifier_type"
down_revision: str | None = "0066_supplier_industry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "supplier_identifier_type"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("char_length(trim(code)) > 0", name="ck_supplier_identifier_type_code_nonempty"),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="ck_supplier_identifier_type_name_nonempty"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_supplier_identifier_type_tenant"),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_supplier_identifier_type"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_supplier_identifier_type_tenant_code"),
    )
    op.execute(f'ALTER TABLE "{_TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{_TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{_TABLE}"
        FOR ALL
        TO piggies_app
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )
    op.add_column("supplier", sa.Column("identifier_type_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_supplier_identifier_type",
        "supplier",
        _TABLE,
        ["tenant_id", "identifier_type_id"],
        ["tenant_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_supplier_identifier_type", "supplier", type_="foreignkey")
    op.drop_column("supplier", "identifier_type_id")
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.drop_table(_TABLE)
