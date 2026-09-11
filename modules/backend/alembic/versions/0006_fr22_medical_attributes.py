"""FR-2.2 capture regulated medical-product attributes.

Revision ID: 0006_fr22_medical_attributes
Revises: 0005_fr21_inventory_items
Create Date: 2026-09-10 19:30:00.000000

Adds requires_vfd, withdrawal_days, storage_condition, and controlled_schedule
to medical_product per the source ERD:

- storage_condition ENUM(ambient, refrigerated, frozen)
- controlled_schedule nullable free text (blank strings rejected)
- withdrawal_days >= 0

Temporary ADD COLUMN defaults backfill existing subtype rows, then are dropped
so new inserts must supply the required regulatory fields explicitly.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_fr22_medical_attributes"
down_revision: str | None = "0005_fr21_inventory_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "medical_product",
        sa.Column(
            "requires_vfd",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "medical_product",
        sa.Column(
            "withdrawal_days",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "medical_product",
        sa.Column(
            "storage_condition",
            sa.String(length=32),
            server_default=sa.text("'ambient'"),
            nullable=False,
        ),
    )
    op.add_column(
        "medical_product",
        sa.Column("controlled_schedule", sa.String(length=64), nullable=True),
    )
    op.create_check_constraint(
        "withdrawal_days_nonnegative",
        "medical_product",
        "withdrawal_days >= 0",
    )
    op.create_check_constraint(
        "storage_condition_allowed",
        "medical_product",
        "storage_condition IN ('ambient', 'frozen', 'refrigerated')",
    )
    op.create_check_constraint(
        "controlled_schedule_nonempty",
        "medical_product",
        "controlled_schedule IS NULL OR char_length(trim(controlled_schedule)) > 0",
    )
    op.create_index(
        "ix_medical_product_tenant_id_requires_vfd",
        "medical_product",
        ["tenant_id"],
        unique=False,
        postgresql_where=sa.text("requires_vfd"),
    )
    # Drop backfill-only defaults so subsequent inserts must set required fields.
    op.alter_column("medical_product", "requires_vfd", server_default=None)
    op.alter_column("medical_product", "withdrawal_days", server_default=None)
    op.alter_column("medical_product", "storage_condition", server_default=None)


def downgrade() -> None:
    op.drop_index(
        "ix_medical_product_tenant_id_requires_vfd",
        table_name="medical_product",
        postgresql_where=sa.text("requires_vfd"),
    )
    op.drop_constraint(
        "controlled_schedule_nonempty",
        "medical_product",
        type_="check",
    )
    op.drop_constraint(
        "storage_condition_allowed",
        "medical_product",
        type_="check",
    )
    op.drop_constraint(
        "withdrawal_days_nonnegative",
        "medical_product",
        type_="check",
    )
    op.drop_column("medical_product", "controlled_schedule")
    op.drop_column("medical_product", "storage_condition")
    op.drop_column("medical_product", "withdrawal_days")
    op.drop_column("medical_product", "requires_vfd")
