"""Provision tenant_admin role code for existing tenants.

Revision ID: 0029_tenant_admin_role
Revises: 0028_count_adj_legs
Create Date: 2026-09-23 18:00:00.000000

Adds the ``tenant_admin`` role row per tenant when missing. Assignments remain
in ``user_role`` (site_id is an assignment anchor; authz treats the capability
as tenant-wide).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029_tenant_admin_role"
down_revision: str | None = "0028_count_adj_legs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO role (tenant_id, id, code, name)
            SELECT t.id, gen_random_uuid(), 'tenant_admin', 'Tenant administrator'
            FROM tenant AS t
            WHERE NOT EXISTS (
                SELECT 1
                FROM role AS r
                WHERE r.tenant_id = t.id
                  AND r.code = 'tenant_admin'
            )
            """
        ),
    )


def downgrade() -> None:
    # Leave role rows in place — removing them would orphan user_role grants.
    pass
