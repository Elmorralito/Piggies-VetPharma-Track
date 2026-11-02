"""Tenant production stages, and a barn's stage.

Revision ID: 0070_production_stage
Revises: 0069_id_type_name_es
Create Date: 2026-10-30 22:10:00.000000

Replaces the fixed ambos/ceba/cria check with a tenant catalog. Existing
product codes are seeded so current rows stay valid. ``ambos`` applies to
every barn stage.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0070_production_stage"
down_revision: str | None = "0069_id_type_name_es"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "production_stage"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("name_es", sa.String(length=128), nullable=True),
        sa.Column("applies_to_all", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(trim(code)) > 0", name="ck_production_stage_code_nonempty"),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="ck_production_stage_name_nonempty"),
        sa.CheckConstraint(
            "name_es IS NULL OR char_length(trim(name_es)) > 0",
            name="ck_production_stage_name_es_nonempty",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_production_stage_tenant"),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_production_stage"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_production_stage_tenant_code"),
    )
    op.create_index("ix_production_stage_tenant_id", _TABLE, ["tenant_id"])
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
    op.execute(
        """
        INSERT INTO production_stage (tenant_id, code, name, name_es, applies_to_all, sort_order)
        SELECT id, 'ambos', 'Both', 'Ambos', true, 0 FROM tenant
        UNION ALL
        SELECT id, 'ceba', 'Finishing', 'Ceba', false, 1 FROM tenant
        UNION ALL
        SELECT id, 'cria', 'Breeding', 'Cría', false, 2 FROM tenant
        """
    )
    for table in ("reference_product", "inventory_item"):
        op.drop_constraint("stage_applicability_allowed", table, type_="check")
        op.alter_column(
            table,
            "stage_applicability",
            existing_type=sa.String(length=16),
            type_=sa.String(length=32),
            existing_nullable=True,
        )
        op.create_check_constraint(
            "stage_applicability_nonempty",
            table,
            "stage_applicability IS NULL OR char_length(trim(stage_applicability)) > 0",
        )
    op.add_column("barn", sa.Column("production_stage_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_barn_production_stage",
        "barn",
        _TABLE,
        ["tenant_id", "production_stage_id"],
        ["tenant_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_barn_production_stage", "barn", type_="foreignkey")
    op.drop_column("barn", "production_stage_id")
    for table in ("inventory_item", "reference_product"):
        op.drop_constraint("stage_applicability_nonempty", table, type_="check")
        op.alter_column(
            table,
            "stage_applicability",
            existing_type=sa.String(length=32),
            type_=sa.String(length=16),
            existing_nullable=True,
        )
        op.create_check_constraint(
            "stage_applicability_allowed",
            table,
            "stage_applicability IS NULL OR stage_applicability IN ('ambos', 'ceba', 'cria')",
        )
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.drop_index("ix_production_stage_tenant_id", table_name=_TABLE)
    op.drop_table(_TABLE)
