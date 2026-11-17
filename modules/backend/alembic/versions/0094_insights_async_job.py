"""Insights async export/import jobs for orchestrator-heavy (#175).

Revision ID: 0094_insights_async_job
Revises: 0093_po_attach_content_null
Create Date: 2026-11-17 01:30:00.000000

API enqueues a row, Hatchet heavy worker fills artifact_text / error_message.
Live Insights GETs stay request-time.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0094_insights_async_job"
down_revision: str | None = "0093_po_attach_content_null"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "insights_async_job"


def _enable_rls(table: str) -> None:
    op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{table}"
        FOR ALL
        TO piggies_app
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "params",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(length=255), nullable=True),
        sa.Column("content_type", sa.String(length=128), nullable=True),
        sa.Column("artifact_text", sa.Text(), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_insights_async_job_status",
        ),
        sa.CheckConstraint(
            "kind IN ("
            "'export_overview', 'export_stock', 'export_waste', "
            "'export_purchasing', 'export_purchasing_monthly', 'export_expiry', "
            "'export_settings', 'import_settings'"
            ")",
            name="ck_insights_async_job_kind",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "requested_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_insights_async_job_requester",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_insights_async_job_tenant_id_status",
        _TABLE,
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_insights_async_job_tenant_id_created_at",
        _TABLE,
        ["tenant_id", "created_at"],
    )
    _enable_rls(_TABLE)


def downgrade() -> None:
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.drop_index("ix_insights_async_job_tenant_id_created_at", table_name=_TABLE)
    op.drop_index("ix_insights_async_job_tenant_id_status", table_name=_TABLE)
    op.drop_table(_TABLE)
