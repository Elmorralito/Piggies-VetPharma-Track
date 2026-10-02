"""Add tenant default UI locale.

Revision ID: 0043_tenant_default_locale
Revises: 0042_tenant_minimum_setup
Create Date: 2026-10-01 19:30:00.000000

Defaults to en_US (English). Product UI currently supports en_US and es_LATAM.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043_tenant_default_locale"
down_revision: str | None = "0042_tenant_minimum_setup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "default_locale",
            sa.String(16),
            nullable=False,
            server_default=sa.text("'en_US'"),
        ),
    )
    op.create_check_constraint(
        "default_locale_known",
        "tenant",
        "default_locale IN ('en_US', 'es_LATAM')",
    )


def downgrade() -> None:
    op.drop_constraint("default_locale_known", "tenant", type_="check")
    op.drop_column("tenant", "default_locale")
