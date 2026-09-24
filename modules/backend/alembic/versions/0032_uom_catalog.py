"""Tenant UoM type and unit catalog tables with default seeds.

Revision ID: 0032_uom_catalog
Revises: 0031_tenant_module_flags
Create Date: 2026-09-23 20:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032_uom_catalog"
down_revision: str | None = "0031_tenant_module_flags"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DEFAULTS: tuple[tuple[str, str, tuple[tuple[str, str], ...]], ...] = (
    ("mass", "Mass", (("kg", "Kilogram"), ("g", "Gram"), ("mg", "Milligram"))),
    ("volume", "Volume", (("L", "Liter"), ("ml", "Milliliter"))),
    ("count", "Count", (("ea", "Each"),)),
    ("dose", "Dose", (("dose", "Dose"), ("doses", "Doses"))),
)


def upgrade() -> None:
    op.create_table(
        "uom_type",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
        sa.CheckConstraint("char_length(trim(code)) > 0", name="uom_type_code_nonempty"),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="uom_type_name_nonempty"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "code"),
    )
    op.create_table(
        "uom_unit",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("type_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
        sa.CheckConstraint("char_length(trim(code)) > 0", name="uom_unit_code_nonempty"),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="uom_unit_name_nonempty"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "type_id"],
            ["uom_type.tenant_id", "uom_type.id"],
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "code"),
    )
    op.create_index("ix_uom_unit_tenant_id_type_id", "uom_unit", ["tenant_id", "type_id"])

    conn = op.get_bind()
    tenants = conn.execute(sa.text("SELECT id FROM tenant")).scalars().all()
    for tenant_id in tenants:
        for type_code, type_name, units in _DEFAULTS:
            type_id = conn.execute(
                sa.text(
                    """
                    INSERT INTO uom_type (tenant_id, code, name)
                    VALUES (:tenant_id, :code, :name)
                    RETURNING id
                    """
                ),
                {"tenant_id": tenant_id, "code": type_code, "name": type_name},
            ).scalar_one()
            for unit_code, unit_name in units:
                conn.execute(
                    sa.text(
                        """
                        INSERT INTO uom_unit (tenant_id, type_id, code, name)
                        VALUES (:tenant_id, :type_id, :code, :name)
                        """
                    ),
                    {
                        "tenant_id": tenant_id,
                        "type_id": type_id,
                        "code": unit_code,
                        "name": unit_name,
                    },
                )


def downgrade() -> None:
    op.drop_index("ix_uom_unit_tenant_id_type_id", table_name="uom_unit")
    op.drop_table("uom_unit")
    op.drop_table("uom_type")
