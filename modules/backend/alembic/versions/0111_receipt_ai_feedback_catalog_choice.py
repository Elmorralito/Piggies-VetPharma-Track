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
# Keep the 0096 name. Do not use op.create_check_constraint with that string —
# Alembic's naming convention double-prefixes ck_<table>_ck_<table>_….
_REASON_CONSTRAINT = "ck_receipt_ai_assist_feedback_reason"
_REASON_CONSTRAINT_ALIASES = (
    _REASON_CONSTRAINT,
    "reason_known",
    "ck_receipt_ai_assist_feedback_reason_known",
    # Truncated double-prefix from a prior 0111 attempt via create_check_constraint.
    "ck_receipt_ai_assist_feedback_ck_receipt_ai_assist_feed_a0ee",
)
_REASON_CHECK = (
    "reason IS NULL OR reason IN ("
    "'should_be_noise', 'should_be_merchandise', 'wrong_catalog', 'other', 'catalog_linked'"
    ")"
)
_REASON_CHECK_DOWN = (
    "reason IS NULL OR reason IN ('should_be_noise', 'should_be_merchandise', 'wrong_catalog', 'other')"
)


def _drop_reason_constraints() -> None:
    for name in _REASON_CONSTRAINT_ALIASES:
        op.execute(sa.text(f'ALTER TABLE "{_TABLE}" DROP CONSTRAINT IF EXISTS "{name}"'))


def upgrade() -> None:
    op.add_column(
        _TABLE,
        sa.Column("chosen_catalog_name", sa.String(length=256), nullable=True),
    )
    _drop_reason_constraints()
    op.execute(sa.text(f'ALTER TABLE "{_TABLE}" ADD CONSTRAINT "{_REASON_CONSTRAINT}" CHECK ({_REASON_CHECK})'))


def downgrade() -> None:
    op.execute(sa.text(f"UPDATE {_TABLE} SET reason = 'other' WHERE reason = 'catalog_linked'"))
    _drop_reason_constraints()
    op.execute(sa.text(f'ALTER TABLE "{_TABLE}" ADD CONSTRAINT "{_REASON_CONSTRAINT}" CHECK ({_REASON_CHECK_DOWN})'))
    op.drop_column(_TABLE, "chosen_catalog_name")
