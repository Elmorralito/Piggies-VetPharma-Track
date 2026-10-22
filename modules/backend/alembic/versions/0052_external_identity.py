"""Tenant-scoped external identity bindings for Google and GitHub login.

Revision ID: 0052_external_identity
Revises: 0051_isolated_procurement_roles
Create Date: 2026-10-21 18:50:00.000000

Binds a provider subject to an existing app_user. Does not create users,
roles, or relax password_hash. RLS matches the other tenant-owned tables.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052_external_identity"
down_revision: str | None = "0051_isolated_procurement_roles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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
        "external_identity",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("issuer", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("email_at_link", sa.String(length=320), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "provider IN ('google', 'github')",
            name="ck_external_identity_provider_known",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_external_identity_app_user_tenant_id_user_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_external_identity"),
        sa.UniqueConstraint(
            "tenant_id",
            "provider",
            "issuer",
            "subject",
            name="uq_external_identity_provider_subject",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "user_id",
            "provider",
            name="uq_external_identity_user_provider",
        ),
    )
    _enable_rls("external_identity")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON external_identity TO piggies_app")


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS tenant_isolation ON "external_identity"')
    op.drop_table("external_identity")
