"""Add optional FEFO consume tenant setting (default on).

Revision ID: 0044_fefo_consume_flag
Revises: 0043_tenant_default_locale
Create Date: 2026-10-02 15:20:00.000000

When ``fefo_consume_enabled`` is true (default), stock consume allocates across
lots by earliest expiry then oldest receipt. When false, each consume line must
name an ``inventory_lot`` (the purchased receipt batch) and only that lot is
drawn down.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044_fefo_consume_flag"
down_revision: str | None = "0043_tenant_default_locale"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "fefo_consume_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "fefo_consume_enabled")
