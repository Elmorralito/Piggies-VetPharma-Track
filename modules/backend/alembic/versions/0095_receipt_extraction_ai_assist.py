"""Persist Kev line triage on receipt extraction runs.

Revision ID: 0095_receipt_ai_assist
Revises: 0094_insights_async_job
Create Date: 2026-11-17 22:40:00.000000

AI classification runs during extraction (not a separate UI click). The JSON
payload mirrors ``POST .../ai-assist`` so the review UI can show suggestions
as soon as the import reaches ``needs_review``.

Note: revision id must fit alembic_version.version_num varchar(32).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0095_receipt_ai_assist"
down_revision: str | None = "0094_insights_async_job"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "receipt_extraction_run",
        sa.Column("ai_assist", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("receipt_extraction_run", "ai_assist")
