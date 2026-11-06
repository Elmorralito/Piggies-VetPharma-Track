"""Optional Spanish labels for UoM types and units.

Revision ID: 0073_uom_name_es
Revises: 0072_prod_stage_desc
Create Date: 2026-11-02 19:05:00.000000

``name`` stays the default / English-facing label. ``name_es`` is optional for
es_LATAM display; code remains the stable key.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0073_uom_name_es"
down_revision: str | None = "0072_prod_stage_desc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("uom_type", sa.Column("name_es", sa.String(length=128), nullable=True))
    op.create_check_constraint(
        "ck_uom_type_name_es_nonempty",
        "uom_type",
        "name_es IS NULL OR char_length(trim(name_es)) > 0",
    )
    op.add_column("uom_unit", sa.Column("name_es", sa.String(length=128), nullable=True))
    op.create_check_constraint(
        "ck_uom_unit_name_es_nonempty",
        "uom_unit",
        "name_es IS NULL OR char_length(trim(name_es)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_uom_unit_name_es_nonempty", "uom_unit", type_="check")
    op.drop_column("uom_unit", "name_es")
    op.drop_constraint("ck_uom_type_name_es_nonempty", "uom_type", type_="check")
    op.drop_column("uom_type", "name_es")
