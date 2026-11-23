"""Add intake_context and optional destination_bin_id to receipt_import for feed-mill intake."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0109_feed_mill_phase2_receipts"
down_revision: str | None = "0108_feed_mill_phase1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add intake_context and optional destination_bin_id on receipt_import."""
    op.add_column(
        "receipt_import",
        sa.Column("intake_context", sa.String(length=32), nullable=False, server_default="general"),
    )
    op.create_check_constraint(
        "ck_receipt_import_intake_context_known",
        "receipt_import",
        "intake_context IN ('general', 'feed_mill')",
    )
    op.add_column(
        "receipt_import",
        sa.Column("destination_bin_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_receipt_import_bin",
        "receipt_import",
        "bin",
        ["tenant_id", "destination_bin_id"],
        ["tenant_id", "id"],
    )


def downgrade() -> None:
    """Drop destination_bin_id and intake_context from receipt_import."""
    op.drop_constraint("fk_receipt_import_bin", "receipt_import", type_="foreignkey")
    op.drop_column("receipt_import", "destination_bin_id")
    op.drop_constraint("ck_receipt_import_intake_context_known", "receipt_import", type_="check")
    op.drop_column("receipt_import", "intake_context")
