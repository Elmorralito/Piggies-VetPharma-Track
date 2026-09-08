"""FR-1.2 add password_hash for owned JWT credential login.

Revision ID: 0002_fr12_user_password_hash
Revises: 0001_fr11_tenant_ownership
Create Date: 2026-09-08 12:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_fr12_user_password_hash"
down_revision: str | None = "0001_fr11_tenant_ownership"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing rows (if any) get a non-loginable placeholder; real hashes are set by app flows.
    op.add_column(
        "app_user",
        sa.Column(
            "password_hash",
            sa.String(length=255),
            nullable=False,
            server_default="!",
        ),
    )
    op.alter_column("app_user", "password_hash", server_default=None)


def downgrade() -> None:
    op.drop_column("app_user", "password_hash")
