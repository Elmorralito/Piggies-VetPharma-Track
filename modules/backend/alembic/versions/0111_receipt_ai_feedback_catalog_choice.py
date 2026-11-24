"""Persist human Similar/Link catalog choices on AI-assist feedback.

Revision ID: 0111_receipt_ai_feedback_catalog_choice
Revises: 0110_feed_mill_phase3_lot_split
Create Date: 2026-11-23 23:20:00.000000

Store-and-review (DEC-RI-6): catalog picks are re-injected into the next Kev
assist run as advisory hints. They never update model weights or finalize stock.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0111_receipt_ai_feedback_catalog_choice"
down_revision: str | None = "0110_feed_mill_phase3_lot_split"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "receipt_ai_assist_feedback"


def upgrade() -> None:
    op.add_column(
        _TABLE,
        sa.Column("chosen_catalog_name", sa.String(length=256), nullable=True),
    )
    op.drop_constraint("reason_known", _TABLE, type_="check")
    op.create_check_constraint(
        "reason_known",
        _TABLE,
        "reason IS NULL OR reason IN ("
        "'should_be_noise', 'should_be_merchandise', 'wrong_catalog', 'other', 'catalog_linked'"
        ")",
    )


def downgrade() -> None:
    op.execute(f"UPDATE {_TABLE} SET reason = 'other' WHERE reason = 'catalog_linked'")
    op.drop_constraint("reason_known", _TABLE, type_="check")
    op.create_check_constraint(
        "reason_known",
        _TABLE,
        "reason IS NULL OR reason IN ('should_be_noise', 'should_be_merchandise', 'wrong_catalog', 'other')",
    )
    op.drop_column(_TABLE, "chosen_catalog_name")
