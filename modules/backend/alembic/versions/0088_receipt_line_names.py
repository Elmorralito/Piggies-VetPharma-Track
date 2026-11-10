"""Reviewed product names for receipt lines.

Revision ID: 0088_receipt_line_names
Revises: 0087_receipt_approver_cancel
Create Date: 2026-11-08 20:40:00.000000

The person reviewing a receipt can correct the name the parser read for a line.
The corrections live on the import, keyed by ``page:line`` of the parsed row, so
the stored extraction evidence stays untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0088_receipt_line_names"
down_revision: str | None = "0087_receipt_approver_cancel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the reviewed-name map."""
    op.add_column(
        "receipt_import",
        sa.Column(
            "line_names",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    """Drop the reviewed-name map."""
    op.drop_column("receipt_import", "line_names")
