"""Split admin_label from user-facing display_name on app_user.

Revision ID: 0056_app_user_admin_label
Revises: 0055_external_identity_cognito
Create Date: 2026-10-23 19:25:00.000000

Tenant admins label users for their directory; the invited person keeps a
separate display_name (seeded provisionally, then adopted from Cognito/IdP).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0056_app_user_admin_label"
down_revision: str | None = "0055_external_identity_cognito"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "app_user",
        sa.Column("admin_label", sa.String(length=255), nullable=True),
    )
    op.execute(sa.text("UPDATE app_user SET admin_label = display_name WHERE admin_label IS NULL"))
    op.alter_column("app_user", "admin_label", nullable=False)
    op.add_column(
        "app_user",
        sa.Column(
            "display_name_provisional",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    # Existing rows already have a real display_name chosen by an admin — treat as adopted.
    op.execute(sa.text("UPDATE app_user SET display_name_provisional = false"))
    op.alter_column("app_user", "display_name_provisional", server_default=None)


def downgrade() -> None:
    op.drop_column("app_user", "display_name_provisional")
    op.drop_column("app_user", "admin_label")
