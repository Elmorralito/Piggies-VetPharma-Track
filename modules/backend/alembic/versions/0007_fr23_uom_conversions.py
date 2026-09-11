"""FR-2.3 model directional per-item UoM conversions.

Revision ID: 0007_fr23_uom_conversions
Revises: 0006_fr22_medical_attributes
Create Date: 2026-09-10 20:00:00.000000

Adds tenant-owned ``uom_conversion`` with directional from→to factors.
``item_id`` NULL means a universal (tenant-wide) factor; a non-null
``item_id`` is an item-specific override. Factors are not assumed invertible.

Partial unique indexes enforce one row per direction pair at each scope.
Ledger factor snapshots remain a later FR-4.x concern (invariant 15).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_fr23_uom_conversions"
down_revision: str | None = "0006_fr22_medical_attributes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "uom_conversion",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("from_uom", sa.String(length=32), nullable=False),
        sa.Column("to_uom", sa.String(length=32), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("factor", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(trim(from_uom)) > 0",
            name="from_uom_nonempty",
        ),
        sa.CheckConstraint(
            "char_length(trim(to_uom)) > 0",
            name="to_uom_nonempty",
        ),
        sa.CheckConstraint(
            "from_uom <> to_uom",
            name="from_to_uom_distinct",
        ),
        sa.CheckConstraint(
            "factor > 0",
            name="factor_positive",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_uom_conversion_tenant_tenant_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_uom_conversion_inventory_item_tenant_id_item_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_uom_conversion"),
    )
    # Universal and item-scoped rows share the same table; NULL item_id is
    # universal. Postgres UNIQUE treats NULLs as distinct, so use partial indexes.
    op.create_index(
        "uq_uom_conversion_tenant_universal_pair",
        "uom_conversion",
        ["tenant_id", "from_uom", "to_uom"],
        unique=True,
        postgresql_where=sa.text("item_id IS NULL"),
    )
    op.create_index(
        "uq_uom_conversion_tenant_item_pair",
        "uom_conversion",
        ["tenant_id", "item_id", "from_uom", "to_uom"],
        unique=True,
        postgresql_where=sa.text("item_id IS NOT NULL"),
    )
    op.create_index(
        "ix_uom_conversion_tenant_id_item_id",
        "uom_conversion",
        ["tenant_id", "item_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_uom_conversion_tenant_id_item_id", table_name="uom_conversion")
    op.drop_index(
        "uq_uom_conversion_tenant_item_pair",
        table_name="uom_conversion",
        postgresql_where=sa.text("item_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_uom_conversion_tenant_universal_pair",
        table_name="uom_conversion",
        postgresql_where=sa.text("item_id IS NULL"),
    )
    op.drop_table("uom_conversion")
