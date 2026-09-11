"""FR-4.3 stock-out lot requirement; FR-4.5 expiry alerts and job runs.

Revision ID: 0014_fr43_fr45_ledger_expiry
Revises: 0013_fr32_lots_and_ledger
Create Date: 2026-09-11 05:00:00.000000

Adds type-specific CHECK that consumption/waste/transfer_out require
``lot_id``, plus ``scheduled_job_run`` and ``lot_expiry_alert`` for
near-expiry scanning with dedupe (FR-4.5).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_fr43_fr45_ledger_expiry"
down_revision: str | None = "0013_fr32_lots_and_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "stock_out_requires_lot",
        "input_transaction",
        "(  movement_type NOT IN ('consumption', 'waste', 'transfer_out')  OR lot_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "transfer_in_requires_lot",
        "input_transaction",
        "(  movement_type <> 'transfer_in'  OR lot_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "correction_requires_adjustment",
        "input_transaction",
        "(  corrects_transaction_id IS NULL  OR movement_type = 'adjustment')",
    )

    op.create_table(
        "scheduled_job_run",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("job_name", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("alerts_emitted", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("alerts_skipped", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('succeeded', 'failed')",
            name="scheduled_job_run_status_known",
        ),
        sa.CheckConstraint("char_length(trim(job_name)) > 0", name="job_name_nonempty"),
        sa.CheckConstraint("alerts_emitted >= 0", name="alerts_emitted_nonneg"),
        sa.CheckConstraint("alerts_skipped >= 0", name="alerts_skipped_nonneg"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_scheduled_job_run_tenant_tenant_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_scheduled_job_run"),
    )
    op.create_index(
        "ix_scheduled_job_run_tenant_id_job_name",
        "scheduled_job_run",
        ["tenant_id", "job_name"],
        unique=False,
    )
    op.create_index(
        "ix_scheduled_job_run_tenant_id_started_at",
        "scheduled_job_run",
        ["tenant_id", "started_at"],
        unique=False,
    )

    op.create_table(
        "lot_expiry_alert",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("lot_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("bin_id", sa.Uuid(), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("within_days", sa.Integer(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("emitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("within_days >= 0", name="within_days_nonneg"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_lot_expiry_alert_tenant_tenant_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_lot_expiry_alert_lot_tenant_id_lot_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_lot_expiry_alert_item_tenant_id_item_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_lot_expiry_alert_bin_tenant_id_bin_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_lot_expiry_alert"),
        sa.UniqueConstraint(
            "tenant_id",
            "lot_id",
            "within_days",
            name="uq_lot_expiry_alert_tenant_lot_within_days",
        ),
    )
    op.create_index(
        "ix_lot_expiry_alert_tenant_id_expiry_date",
        "lot_expiry_alert",
        ["tenant_id", "expiry_date"],
        unique=False,
    )
    op.create_index(
        "ix_lot_expiry_alert_tenant_id_emitted_at",
        "lot_expiry_alert",
        ["tenant_id", "emitted_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_lot_expiry_alert_tenant_id_emitted_at", table_name="lot_expiry_alert")
    op.drop_index("ix_lot_expiry_alert_tenant_id_expiry_date", table_name="lot_expiry_alert")
    op.drop_table("lot_expiry_alert")

    op.drop_index("ix_scheduled_job_run_tenant_id_started_at", table_name="scheduled_job_run")
    op.drop_index("ix_scheduled_job_run_tenant_id_job_name", table_name="scheduled_job_run")
    op.drop_table("scheduled_job_run")

    op.drop_constraint("correction_requires_adjustment", "input_transaction", type_="check")
    op.drop_constraint("transfer_in_requires_lot", "input_transaction", type_="check")
    op.drop_constraint("stock_out_requires_lot", "input_transaction", type_="check")
