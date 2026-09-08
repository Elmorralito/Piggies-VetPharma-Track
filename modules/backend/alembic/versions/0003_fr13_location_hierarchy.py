"""FR-1.3 model the site-to-bin location hierarchy.

Revision ID: 0003_fr13_location_hierarchy
Revises: 0002_fr12_user_password_hash
Create Date: 2026-09-08 15:10:00.000000

Constraint names follow CONSTRAINT_NAMING_CONVENTION on Base.metadata.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_fr13_location_hierarchy"
down_revision: str | None = "0002_fr12_user_password_hash"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "site",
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_site_tenant_tenant_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_site"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_site_tenant_id_code"),
    )

    op.create_table(
        "barn",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_barn_site_tenant_id_site_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_barn"),
        sa.UniqueConstraint("tenant_id", "site_id", "code", name="uq_barn_tenant_id_site_id_code"),
    )
    op.create_index("ix_barn_tenant_id_site_id", "barn", ["tenant_id", "site_id"], unique=False)

    op.create_table(
        "pen",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("barn_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "barn_id"],
            ["barn.tenant_id", "barn.id"],
            name="fk_pen_barn_tenant_id_barn_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_pen"),
        sa.UniqueConstraint("tenant_id", "barn_id", "code", name="uq_pen_tenant_id_barn_id_code"),
    )
    op.create_index("ix_pen_tenant_id_barn_id", "pen", ["tenant_id", "barn_id"], unique=False)

    op.create_table(
        "bin",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("pen_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("capacity_quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("capacity_uom", sa.String(length=32), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "("
            "  (capacity_quantity IS NULL AND capacity_uom IS NULL)"
            "  OR (capacity_quantity IS NOT NULL AND capacity_uom IS NOT NULL"
            "      AND capacity_quantity > 0)"
            ")",
            name="capacity_pair",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "pen_id"],
            ["pen.tenant_id", "pen.id"],
            name="fk_bin_pen_tenant_id_pen_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_bin"),
        sa.UniqueConstraint("tenant_id", "pen_id", "code", name="uq_bin_tenant_id_pen_id_code"),
    )
    op.create_index("ix_bin_tenant_id_pen_id", "bin", ["tenant_id", "pen_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_bin_tenant_id_pen_id", table_name="bin")
    op.drop_table("bin")
    op.drop_index("ix_pen_tenant_id_barn_id", table_name="pen")
    op.drop_table("pen")
    op.drop_index("ix_barn_tenant_id_site_id", table_name="barn")
    op.drop_table("barn")
    op.drop_table("site")
