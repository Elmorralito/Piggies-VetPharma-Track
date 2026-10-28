"""Default allow_access_requests off for new tenants.

Revision ID: 0064_access_req_default_off
Revises: 0063_pr_line_product
Create Date: 2026-10-28 16:30:00.000000

Product docs treat join requests as opt-in. Existing tenants keep their
current flag; only the column default changes for newly created tenants.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0064_access_req_default_off"
down_revision: str | None = "0063_pr_line_product"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "tenant",
        "allow_access_requests",
        existing_type=sa.Boolean(),
        server_default=sa.text("false"),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "tenant",
        "allow_access_requests",
        existing_type=sa.Boolean(),
        server_default=sa.text("true"),
        existing_nullable=False,
    )
