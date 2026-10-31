"""Optional production stage on site, pen, and bin (inherit when null).

Revision ID: 0071_loc_stage_inherit
Revises: 0070_production_stage
Create Date: 2026-10-30 22:20:00.000000

Barn already has production_stage_id. Null on any node means inherit the
effective stage from the parent (site → barn → pen → bin).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0071_loc_stage_inherit"
down_revision: str | None = "0070_production_stage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table, fk_name in (
        ("site", "fk_site_production_stage"),
        ("pen", "fk_pen_production_stage"),
        ("bin", "fk_bin_production_stage"),
    ):
        op.add_column(table, sa.Column("production_stage_id", sa.Uuid(), nullable=True))
        op.create_foreign_key(
            fk_name,
            table,
            "production_stage",
            ["tenant_id", "production_stage_id"],
            ["tenant_id", "id"],
        )


def downgrade() -> None:
    for table, fk_name in (
        ("bin", "fk_bin_production_stage"),
        ("pen", "fk_pen_production_stage"),
        ("site", "fk_site_production_stage"),
    ):
        op.drop_constraint(fk_name, table, type_="foreignkey")
        op.drop_column(table, "production_stage_id")
