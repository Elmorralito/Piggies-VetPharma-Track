"""Organization toggle for the Insights Deep Analysis dashboard tab.

Revision ID: 0113_dashboard_deep_analysis_tab
Revises: 0112_drop_bi_superset_views
Create Date: 2026-11-26 14:50:00.000000

Defaults on so existing tenants keep Deep Analysis available; tenant admins
can hide the tab like the other dashboard reports.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0113_dashboard_deep_analysis_tab"
down_revision: str | None = "0112_drop_bi_superset_views"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "dashboard_deep_analysis_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "dashboard_deep_analysis_enabled")
