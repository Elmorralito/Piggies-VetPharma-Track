"""Add the supplier invoice date on a purchase order.

Revision ID: 0076_po_invoice_date
Revises: 0075_builtin_stage_desc
Create Date: 2026-11-04 22:40:00.000000

The invoice date is the day the supplier issued the receipt. It is not
``created_at`` and it is not ``confirmed_at``.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0076_po_invoice_date"
down_revision: str | None = "0075_builtin_stage_desc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("purchase_order", sa.Column("invoice_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("purchase_order", "invoice_date")
