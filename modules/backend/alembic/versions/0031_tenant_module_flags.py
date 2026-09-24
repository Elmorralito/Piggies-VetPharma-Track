"""Add tenant module enable flags for compliance and replenishment.

Revision ID: 0031_tenant_module_flags
Revises: 0030_pen_bin_hierarchy_flag
Create Date: 2026-09-23 19:35:00.000000

When a module flag is false, the workbench hides that module and related API
routes reject with MODULE_DISABLED. Defaults are enabled so existing tenants
keep current behavior.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031_tenant_module_flags"
down_revision: str | None = "0030_pen_bin_hierarchy_flag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "compliance_module_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "replenishment_module_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant", "replenishment_module_enabled")
    op.drop_column("tenant", "compliance_module_enabled")
