"""Add tenant module flags for transfers, ledger, and feed mill.

Revision ID: 0033_more_tenant_module_flags
Revises: 0032_uom_catalog
Create Date: 2026-09-23 19:50:00.000000

Soft flags only. Defaults enabled so existing tenants keep current behavior.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033_more_tenant_module_flags"
down_revision: str | None = "0032_uom_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "transfers_module_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "ledger_module_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "feed_mill_module_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "feed_mill_module_enabled")
    op.drop_column("tenant", "ledger_module_enabled")
    op.drop_column("tenant", "transfers_module_enabled")
