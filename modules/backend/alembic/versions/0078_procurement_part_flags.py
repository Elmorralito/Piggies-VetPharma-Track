"""Split Compras into requests, orders, and site receiving.

Revision ID: 0078_procurement_part_flags
Revises: 0077_consume_module_flag
Create Date: 2026-11-05 15:40:00.000000

Soft flags only. Defaults enabled so existing tenants keep all three parts.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0078_procurement_part_flags"
down_revision: str | None = "0077_consume_module_flag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for name in (
        "procurement_requests_enabled",
        "procurement_orders_enabled",
        "procurement_receive_enabled",
    ):
        op.add_column(
            "tenant",
            sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text("true")),
        )


def downgrade() -> None:
    for name in (
        "procurement_receive_enabled",
        "procurement_orders_enabled",
        "procurement_requests_enabled",
    ):
        op.drop_column("tenant", name)
