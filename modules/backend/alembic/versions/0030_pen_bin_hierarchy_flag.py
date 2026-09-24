"""Add optional pen/bin hierarchy tenant setting (default off).

Revision ID: 0030_pen_bin_hierarchy_flag
Revises: 0029_tenant_admin_role
Create Date: 2026-09-23 18:30:00.000000

When ``pen_bin_hierarchy_enabled`` is false, the UI hides pen/bin management and
creating a barn auto-provisions a default pen+bin for inventory (stock remains
bin-scoped in the ledger).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_pen_bin_hierarchy_flag"
down_revision: str | None = "0029_tenant_admin_role"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "pen_bin_hierarchy_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "pen_bin_hierarchy_enabled")
