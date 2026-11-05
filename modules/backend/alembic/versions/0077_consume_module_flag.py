"""Add a tenant flag that shows or hides Consume.

Revision ID: 0077_consume_module_flag
Revises: 0076_po_invoice_date
Create Date: 2026-11-05 15:30:00.000000

Soft flag only. Default enabled so existing tenants keep Consume.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0077_consume_module_flag"
down_revision: str | None = "0076_po_invoice_date"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "consume_module_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "consume_module_enabled")
