"""Optional supplier industry for sector autocomplete.

Revision ID: 0066_supplier_industry
Revises: 0065_supplier_contacts
Create Date: 2026-10-30 15:10:00.000000

Industry is optional free text. Suggestions are the distinct values already
stored on suppliers in the same tenant.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0066_supplier_industry"
down_revision: str | None = "0065_supplier_contacts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("supplier", sa.Column("industry", sa.String(length=128), nullable=True))
    op.create_check_constraint(
        "ck_supplier_industry_nonempty",
        "supplier",
        "industry IS NULL OR char_length(trim(industry)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_supplier_industry_nonempty", "supplier", type_="check")
    op.drop_column("supplier", "industry")
