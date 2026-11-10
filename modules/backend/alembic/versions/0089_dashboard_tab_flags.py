"""Organization toggles for dashboard tabs other than Summary.

Revision ID: 0089_dashboard_tab_flags
Revises: 0088_receipt_line_names
Create Date: 2026-11-09 18:00:00.000000

Summary stays available. The other dashboard tabs default on so existing
organizations keep the tabs they already see.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0089_dashboard_tab_flags"
down_revision: str | None = "0088_receipt_line_names"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FLAGS = (
    "dashboard_purchasing_enabled",
    "dashboard_monthly_enabled",
    "dashboard_stock_enabled",
    "dashboard_waste_enabled",
    "dashboard_balance_enabled",
)


def upgrade() -> None:
    for name in _FLAGS:
        op.add_column(
            "tenant",
            sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text("true")),
        )


def downgrade() -> None:
    for name in reversed(_FLAGS):
        op.drop_column("tenant", name)
