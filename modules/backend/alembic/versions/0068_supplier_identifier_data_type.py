"""Data type for a supplier identification number.

Revision ID: 0068_id_data_type
Revises: 0067_supplier_identifier_type
Create Date: 2026-10-30 16:50:00.000000

The number itself stays varchar. This column only records which check the
API and the supplier form apply: alphanumeric, numeric, or numeric with a
check digit.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0068_id_data_type"
down_revision: str | None = "0067_supplier_identifier_type"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "supplier_identifier_type",
        sa.Column(
            "data_type",
            sa.String(length=32),
            server_default=sa.text("'alphanumeric'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_supplier_identifier_type_data_type",
        "supplier_identifier_type",
        "data_type IN ('alphanumeric', 'numeric', 'numeric_check_digit')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_supplier_identifier_type_data_type",
        "supplier_identifier_type",
        type_="check",
    )
    op.drop_column("supplier_identifier_type", "data_type")
