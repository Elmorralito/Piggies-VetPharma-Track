"""Add deleted_at for soft-deletable master entities.

Revision ID: 0046_deleted_at
Revises: 0045_created_by_user
Create Date: 2026-10-02 18:50:00.000000

Complements ``is_active`` with an explicit soft-delete timestamp so search can
filter ``deleted:>=…`` / ``deleted:true``. Null means not deleted.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046_deleted_at"
down_revision: str | None = "0045_created_by_user"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES: tuple[str, ...] = (
    "inventory_item",
    "supplier",
    "site",
    "barn",
    "pen",
    "bin",
)


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(
            table,
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            f"ix_{table}_tenant_id_deleted_at",
            table,
            ["tenant_id", "deleted_at"],
        )


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.drop_index(f"ix_{table}_tenant_id_deleted_at", table_name=table)
        op.drop_column(table, "deleted_at")
