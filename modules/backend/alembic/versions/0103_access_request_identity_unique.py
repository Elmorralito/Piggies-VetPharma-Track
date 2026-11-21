"""Scope pending access-request uniqueness to provider + issuer + subject.

Revision ID: 0103_access_request_identity_unique
Revises: 0102_module_read_write_permissions
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0103_access_request_identity_unique"
down_revision: str | None = "0102_module_read_write_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "tenant_access_request"


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_tenant_access_request_pending_sub")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_tenant_access_request_pending_identity
        ON tenant_access_request (tenant_id, requester_provider, requester_iss, requester_sub)
        WHERE status = 'pending'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_tenant_access_request_pending_identity")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_tenant_access_request_pending_sub
        ON tenant_access_request (tenant_id, requester_sub)
        WHERE status = 'pending'
        """
    )
