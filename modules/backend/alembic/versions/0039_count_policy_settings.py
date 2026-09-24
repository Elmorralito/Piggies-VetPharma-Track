"""Add tenant count policy settings (tolerance, approver threshold, stale days).

Revision ID: 0039_count_policy_settings
Revises: 0038_purchase_requests
Create Date: 2026-09-24 05:00:00.000000

Defaults preserve P0/P1 behavior: tolerance 0, no distinct-approver gate, 7-day due window.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039_count_policy_settings"
down_revision: str | None = "0038_purchase_requests"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "count_variance_tolerance",
            sa.Numeric(18, 6),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "count_approver_threshold",
            sa.Numeric(18, 6),
            nullable=True,
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "count_stale_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("7"),
        ),
    )
    op.create_check_constraint(
        "tenant_count_variance_tolerance_non_negative",
        "tenant",
        "count_variance_tolerance >= 0",
    )
    op.create_check_constraint(
        "tenant_count_approver_threshold_non_negative",
        "tenant",
        "count_approver_threshold IS NULL OR count_approver_threshold >= 0",
    )
    op.create_check_constraint(
        "tenant_count_stale_days_positive",
        "tenant",
        "count_stale_days >= 1 AND count_stale_days <= 365",
    )


def downgrade() -> None:
    op.drop_constraint("tenant_count_stale_days_positive", "tenant", type_="check")
    op.drop_constraint("tenant_count_approver_threshold_non_negative", "tenant", type_="check")
    op.drop_constraint("tenant_count_variance_tolerance_non_negative", "tenant", type_="check")
    op.drop_column("tenant", "count_stale_days")
    op.drop_column("tenant", "count_approver_threshold")
    op.drop_column("tenant", "count_variance_tolerance")
