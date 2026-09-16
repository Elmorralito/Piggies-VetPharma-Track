"""NFR-7.1: correlation/idempotency metadata on outbox + idempotency rows.

Revision ID: 0024_nfr71_correlation_metadata
Revises: 0023_nfr41_rls_tenant_isolation
Create Date: 2026-09-16 02:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_nfr71_correlation_metadata"
down_revision: str | None = "0023_nfr41_rls_tenant_isolation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outbox_event",
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "idempotency_record",
        sa.Column("correlation_id", sa.Uuid(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("idempotency_record", "correlation_id")
    op.drop_column("outbox_event", "idempotency_key")
