"""Optional Spanish label for supplier identification types.

Revision ID: 0069_id_type_name_es
Revises: 0068_id_data_type
Create Date: 2026-10-30 17:30:00.000000

``name`` stays the default / English-facing label. ``name_es`` is optional for
es_LATAM display; code remains the stable key.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0069_id_type_name_es"
down_revision: str | None = "0068_id_data_type"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "supplier_identifier_type",
        sa.Column("name_es", sa.String(length=128), nullable=True),
    )
    op.create_check_constraint(
        "ck_supplier_identifier_type_name_es_nonempty",
        "supplier_identifier_type",
        "name_es IS NULL OR char_length(trim(name_es)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_supplier_identifier_type_name_es_nonempty",
        "supplier_identifier_type",
        type_="check",
    )
    op.drop_column("supplier_identifier_type", "name_es")
