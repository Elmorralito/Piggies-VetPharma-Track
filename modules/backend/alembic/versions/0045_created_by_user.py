"""Add created_by_user_id to creatable master entities.

Revision ID: 0045_created_by_user
Revises: 0044_fefo_consume_flag
Create Date: 2026-10-02 18:40:00.000000

Tracks the authenticated user who created catalog, procurement, and location
rows. Nullable so existing rows remain valid; new writes set the FK from
``AuthContext.user_id``. Transactional entities already store actor fields.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0045_created_by_user"
down_revision: str | None = "0044_fefo_consume_flag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES: tuple[str, ...] = (
    "inventory_item",
    "supplier",
    "purchase_order",
    "site",
    "barn",
    "pen",
    "bin",
)


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(
            table,
            sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        )
        op.create_foreign_key(
            f"fk_{table}_created_by",
            table,
            "app_user",
            ["tenant_id", "created_by_user_id"],
            ["tenant_id", "id"],
        )
        op.create_index(
            f"ix_{table}_tenant_id_created_by_user_id",
            table,
            ["tenant_id", "created_by_user_id"],
        )


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.drop_index(f"ix_{table}_tenant_id_created_by_user_id", table_name=table)
        op.drop_constraint(f"fk_{table}_created_by", table, type_="foreignkey")
        op.drop_column(table, "created_by_user_id")
