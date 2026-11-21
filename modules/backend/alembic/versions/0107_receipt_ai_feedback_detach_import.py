"""Allow AI assist feedback to outlive cancelled receipt imports.

Revision ID: 0107_receipt_ai_feedback_detach_import
Revises: 0105_reference_product_tag
Create Date: 2026-11-21 19:10:00.000000

On cancel/purge, ``receipt_import_id`` is cleared so tuning labels stay in the
tenant for review (DEC-RI-6) without blocking import deletion.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0107_receipt_ai_feedback_detach_import"
down_revision: str | None = "0105_reference_product_tag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "receipt_ai_assist_feedback"
_COLUMN = "receipt_import_id"
_SOURCE = "source_receipt_import_id"


def upgrade() -> None:
    op.alter_column(
        _TABLE,
        _COLUMN,
        existing_type=sa.Uuid(),
        nullable=True,
    )
    op.add_column(_TABLE, sa.Column(_SOURCE, sa.Uuid(), nullable=True))
    op.execute(
        sa.text(f"UPDATE {_TABLE} SET {_SOURCE} = {_COLUMN} WHERE {_SOURCE} IS NULL AND {_COLUMN} IS NOT NULL"),
    )
    op.create_index(
        "ix_receipt_ai_assist_feedback_tenant_detached",
        _TABLE,
        ["tenant_id", "updated_at"],
        postgresql_where=sa.text(f"{_COLUMN} IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_receipt_ai_assist_feedback_tenant_detached", table_name=_TABLE)
    op.execute(
        sa.text(f'DELETE FROM "{_TABLE}" WHERE {_COLUMN} IS NULL'),
    )
    op.drop_column(_TABLE, _SOURCE)
    op.alter_column(
        _TABLE,
        _COLUMN,
        existing_type=sa.Uuid(),
        nullable=False,
    )
