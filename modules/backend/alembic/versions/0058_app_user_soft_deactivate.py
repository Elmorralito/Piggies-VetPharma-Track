"""Soft-deactivate columns on app_user.

Revision ID: 0058_app_user_soft_deactivate
Revises: 0057_tenant_access_request
Create Date: 2026-10-27 16:50:00.000000

Adds ``is_active`` + ``deleted_at`` so tenant admins can retire a membership
without hard-deleting the row (history and actor FKs stay intact).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0058_app_user_soft_deactivate"
down_revision: str | None = "0057_tenant_access_request"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "app_user",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "app_user",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_app_user_tenant_id_is_active",
        "app_user",
        ["tenant_id", "is_active"],
    )
    op.create_index(
        "ix_app_user_tenant_id_deleted_at",
        "app_user",
        ["tenant_id", "deleted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_app_user_tenant_id_deleted_at", table_name="app_user")
    op.drop_index("ix_app_user_tenant_id_is_active", table_name="app_user")
    op.drop_column("app_user", "deleted_at")
    op.drop_column("app_user", "is_active")
