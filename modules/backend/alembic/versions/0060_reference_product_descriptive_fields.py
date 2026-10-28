"""Add descriptive text fields on reference_product.

Revision ID: 0060_ref_product_fields
Revises: 0059_session_idle_timeout
Create Date: 2026-10-28 14:20:00.000000

Nullable free-text fields for catalog reference products:
characteristics, how_to_apply, and warnings (all item classes).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060_ref_product_fields"
down_revision: str | None = "0059_session_idle_timeout"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "reference_product",
        sa.Column("characteristics", sa.Text(), nullable=True),
    )
    op.add_column(
        "reference_product",
        sa.Column("how_to_apply", sa.Text(), nullable=True),
    )
    op.add_column(
        "reference_product",
        sa.Column("warnings", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "characteristics_nonempty",
        "reference_product",
        "characteristics IS NULL OR char_length(trim(characteristics)) > 0",
    )
    op.create_check_constraint(
        "how_to_apply_nonempty",
        "reference_product",
        "how_to_apply IS NULL OR char_length(trim(how_to_apply)) > 0",
    )
    op.create_check_constraint(
        "warnings_nonempty",
        "reference_product",
        "warnings IS NULL OR char_length(trim(warnings)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint("warnings_nonempty", "reference_product", type_="check")
    op.drop_constraint("how_to_apply_nonempty", "reference_product", type_="check")
    op.drop_constraint("characteristics_nonempty", "reference_product", type_="check")
    op.drop_column("reference_product", "warnings")
    op.drop_column("reference_product", "how_to_apply")
    op.drop_column("reference_product", "characteristics")
