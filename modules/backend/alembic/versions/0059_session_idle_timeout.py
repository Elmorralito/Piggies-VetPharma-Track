"""Tenant session idle timeout setting.

Revision ID: 0059_session_idle_timeout
Revises: 0058_app_user_soft_deactivate
Create Date: 2026-10-27 17:20:00.000000

Adds ``session_idle_timeout_minutes`` (default 15) for sliding JWT idle policy
enforced via Redis when REDIS_URL is configured.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0059_session_idle_timeout"
down_revision: str | None = "0058_app_user_soft_deactivate"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "session_idle_timeout_minutes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("15"),
        ),
    )
    op.create_check_constraint(
        "ck_tenant_session_idle_timeout_minutes",
        "tenant",
        "session_idle_timeout_minutes >= 5 AND session_idle_timeout_minutes <= 240",
    )


def downgrade() -> None:
    op.drop_constraint("ck_tenant_session_idle_timeout_minutes", "tenant", type_="check")
    op.drop_column("tenant", "session_idle_timeout_minutes")
