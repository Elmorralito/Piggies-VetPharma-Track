"""Add tenant consumption/purchase tracking window settings.

Revision ID: 0040_tracking_window_settings
Revises: 0039_count_policy_settings
Create Date: 2026-09-28 21:30:00.000000

Defaults: monthly buckets, 3-period moving average, ±25% band.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040_tracking_window_settings"
down_revision: str | None = "0039_count_policy_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "tracking_granularity",
            sa.String(8),
            nullable=False,
            server_default=sa.text("'month'"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "tracking_lookback_periods",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("3"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "tracking_tolerance_mode",
            sa.String(8),
            nullable=False,
            server_default=sa.text("'percent'"),
        ),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "tracking_tolerance_value",
            sa.Numeric(18, 6),
            nullable=False,
            server_default=sa.text("25"),
        ),
    )
    op.create_check_constraint(
        "tracking_granularity_known",
        "tenant",
        "tracking_granularity IN ('week', 'month')",
    )
    op.create_check_constraint(
        "tracking_lookback_periods_range",
        "tenant",
        "tracking_lookback_periods >= 1 AND tracking_lookback_periods <= 24",
    )
    op.create_check_constraint(
        "tracking_tolerance_mode_known",
        "tenant",
        "tracking_tolerance_mode IN ('percent', 'stddev')",
    )
    op.create_check_constraint(
        "tracking_tolerance_value_non_negative",
        "tenant",
        "tracking_tolerance_value >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("tracking_tolerance_value_non_negative", "tenant", type_="check")
    op.drop_constraint("tracking_tolerance_mode_known", "tenant", type_="check")
    op.drop_constraint("tracking_lookback_periods_range", "tenant", type_="check")
    op.drop_constraint("tracking_granularity_known", "tenant", type_="check")
    op.drop_column("tenant", "tracking_tolerance_value")
    op.drop_column("tenant", "tracking_tolerance_mode")
    op.drop_column("tenant", "tracking_lookback_periods")
    op.drop_column("tenant", "tracking_granularity")
