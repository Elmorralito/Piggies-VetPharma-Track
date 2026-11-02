"""Add optional description on production_stage.

Revision ID: 0072_prod_stage_desc
Revises: 0071_loc_stage_inherit
Create Date: 2026-11-02 18:40:00.000000

Free-text notes for when a stage applies. Blank clears to null.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0072_prod_stage_desc"
down_revision: str | None = "0071_loc_stage_inherit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "production_stage"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("description", sa.String(length=512), nullable=True))
    op.create_check_constraint(
        "ck_production_stage_description_nonempty",
        _TABLE,
        "description IS NULL OR char_length(trim(description)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_production_stage_description_nonempty", _TABLE, type_="check")
    op.drop_column(_TABLE, "description")
