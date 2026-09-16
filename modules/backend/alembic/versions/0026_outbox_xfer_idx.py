"""Outbox claim index + one initiated transfer per lot.

Revision ID: 0026_outbox_xfer_idx
Revises: 0025_uq_correction
Create Date: 2026-09-16 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026_outbox_xfer_idx"
down_revision: str | None = "0025_uq_correction"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_outbox_event_pending_claim",
        "outbox_event",
        ["tenant_id", "created_at", "id"],
        unique=False,
        postgresql_where=sa.text("publish_status = 'pending'"),
        sqlite_where=sa.text("publish_status = 'pending'"),
    )
    op.create_index(
        "uq_stock_transfer_tenant_lot_initiated",
        "stock_transfer",
        ["tenant_id", "lot_id"],
        unique=True,
        postgresql_where=sa.text("status = 'initiated'"),
        sqlite_where=sa.text("status = 'initiated'"),
    )


def downgrade() -> None:
    op.drop_index("uq_stock_transfer_tenant_lot_initiated", table_name="stock_transfer")
    op.drop_index("ix_outbox_event_pending_claim", table_name="outbox_event")
