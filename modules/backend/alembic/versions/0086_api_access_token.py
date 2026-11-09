"""Personal API access tokens.

Revision ID: 0086_api_access_token
Revises: 0085_receipt_lot_cost_index
Create Date: 2026-11-07 14:20:00.000000

Stores a hash of each personal token. The plaintext is never written. Row-level
security matches the other tenant tables, and piggies_app receives the same
table grants the default privileges give newer tables.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0086_api_access_token"
down_revision: str | None = "0085_receipt_lot_cost_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "api_access_token"


def upgrade() -> None:
    """Create the token table, its hash uniqueness, and tenant isolation."""
    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("token_prefix", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("char_length(btrim(name)) > 0", name="api_access_token_name_nonempty"),
        sa.CheckConstraint("expires_at > created_at", name="api_access_token_expires_after_create"),
        sa.ForeignKeyConstraint(["tenant_id", "user_id"], ["app_user.tenant_id", "app_user.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "revoked_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint("token_hash", name="uq_api_access_token_hash"),
    )
    op.create_index("ix_api_access_token_tenant_user", _TABLE, ["tenant_id", "user_id"])
    op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{_TABLE}" TO piggies_app')
    op.execute(f'ALTER TABLE "{_TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{_TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{_TABLE}"
        FOR ALL
        TO piggies_app
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    """Drop the token table."""
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.drop_index("ix_api_access_token_tenant_user", table_name=_TABLE)
    op.drop_table(_TABLE)
