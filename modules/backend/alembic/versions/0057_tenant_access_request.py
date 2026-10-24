"""Tenant access requests + per-tenant allow flag.

Revision ID: 0057_tenant_access_request
Revises: 0056_app_user_admin_label
Create Date: 2026-10-23 19:45:00.000000

Allows a Cognito-proved user who already belongs to ≥1 tenant to request
membership in another tenant by exact slug. Admins approve/reject under RLS.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0057_tenant_access_request"
down_revision: str | None = "0056_app_user_admin_label"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "tenant_access_request"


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
    op.add_column(
        "tenant",
        sa.Column(
            "allow_access_requests",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )

    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("requester_email", sa.String(length=320), nullable=False),
        sa.Column("requester_sub", sa.String(length=255), nullable=False),
        sa.Column("requester_iss", sa.String(length=255), nullable=False),
        sa.Column("requester_provider", sa.String(length=32), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("decision_note", sa.String(length=500), nullable=True),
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
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
            name="ck_tenant_access_request_status",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_tenant_access_request_tenant"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "decided_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_tenant_access_request_decided_by",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_tenant_access_request"),
    )
    op.create_index(
        "ix_tenant_access_request_tenant_status",
        _TABLE,
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_tenant_access_request_requester_sub_created",
        _TABLE,
        ["requester_sub", "created_at"],
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_tenant_access_request_pending_sub
        ON tenant_access_request (tenant_id, requester_sub)
        WHERE status = 'pending'
        """
    )
    _enable_rls(_TABLE)


def downgrade() -> None:
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.execute(f'ALTER TABLE "{_TABLE}" NO FORCE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{_TABLE}" DISABLE ROW LEVEL SECURITY')
    op.drop_index("uq_tenant_access_request_pending_sub", table_name=_TABLE)
    op.drop_index("ix_tenant_access_request_requester_sub_created", table_name=_TABLE)
    op.drop_index("ix_tenant_access_request_tenant_status", table_name=_TABLE)
    op.drop_table(_TABLE)
    op.drop_column("tenant", "allow_access_requests")
