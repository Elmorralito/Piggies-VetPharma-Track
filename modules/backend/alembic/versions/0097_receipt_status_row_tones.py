"""Tenant-configurable receipt history row tones.

Revision ID: 0097_receipt_status_row_tones
Revises: 0096_receipt_ai_assist_feedback
Create Date: 2026-11-19 20:40:00.000000

Stores state→tone tokens for the saved-receipts table (Operate scan hierarchy).
Empty object means workbench defaults.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0097_receipt_status_row_tones"
down_revision: str | None = "0096_receipt_ai_assist_feedback"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "receipt_status_row_tones",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "receipt_status_row_tones")
