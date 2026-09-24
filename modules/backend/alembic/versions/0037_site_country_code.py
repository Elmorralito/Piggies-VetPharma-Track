"""Add optional ISO country code on site (code only — catalog stays in JSON).

Revision ID: 0037_site_country_code
Revises: 0036_reference_product
Create Date: 2026-09-24 02:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037_site_country_code"
down_revision: str | None = "0036_reference_product"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "site",
        sa.Column("country_code", sa.String(length=2), nullable=True),
    )
    op.create_check_constraint(
        "ck_site_country_code_iso3166",
        "site",
        "country_code IS NULL OR (char_length(country_code) = 2 AND country_code = upper(country_code))",
    )


def downgrade() -> None:
    op.drop_constraint("ck_site_country_code_iso3166", "site", type_="check")
    op.drop_column("site", "country_code")
