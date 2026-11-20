"""Correction audit field chip tones (tenant-configurable).

Revision ID: 0101_correction_audit_field_tones
Revises: 0100_line_transfer_corrections
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0101_correction_audit_field_tones"
down_revision: str | None = "0100_line_transfer_corrections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "correction_audit_field_tones",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "correction_audit_field_tones")
