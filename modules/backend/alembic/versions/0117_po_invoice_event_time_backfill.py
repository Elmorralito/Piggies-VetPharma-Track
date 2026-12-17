"""Backfill PO confirm and receipt facts from invoice_date (noon UTC).

Revision ID: 0117_po_invoice_event_time_backfill
Revises: 0116_supplier_receipt_total_formula
Create Date: 2026-12-12 20:20:00.000000

Aligns historical rows uploaded/confirmed in bulk with supplier invoice dates so
Balance and purchasing charts bucket activity by purchase time.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from piggies_vetpharma_track.infrastructure.persistence.po_invoice_event_time_backfill import (
    apply_backfill,
)

revision: str = "0117_po_invoice_event_time_backfill"
down_revision: str | None = "0116_supplier_receipt_total_formula"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    apply_backfill(op.get_bind(), tenant_id=None)


def downgrade() -> None:
    # Historical confirmed_at / occurred_at values are not recoverable.
    pass
