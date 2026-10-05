"""Isolated built-in roles for purchase requests, orders, and receive.

Revision ID: 0051_isolated_procurement_roles
Revises: 0050_role_permissions
Create Date: 2026-10-05 14:30:00.000000

Adds site-scoped system roles so those procurement caps can be granted
without inventory_manager. Existing inventory_manager grants keep all three.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from piggies_vetpharma_track.domain.identity.permissions import BUILTIN_ROLE_PERMISSIONS

revision: str = "0051_isolated_procurement_roles"
down_revision: str | None = "0050_role_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO role (tenant_id, id, code, name, is_system)
        SELECT t.id, gen_random_uuid(), v.code, v.name, true
        FROM tenant t
        CROSS JOIN (
            VALUES
                ('procurement_requests'::varchar, 'Purchase requests'::varchar),
                ('procurement_orders'::varchar, 'Purchase orders'::varchar),
                ('procurement_receive'::varchar, 'Receive at site'::varchar)
        ) AS v(code, name)
        WHERE NOT EXISTS (
            SELECT 1 FROM role r
            WHERE r.tenant_id = t.id AND r.code = v.code
        )
        """
    )
    bind = op.get_bind()
    for role_code, permissions in BUILTIN_ROLE_PERMISSIONS.items():
        for permission in sorted(permissions):
            bind.execute(
                sa.text(
                    """
                    INSERT INTO role_permission (tenant_id, role_id, permission_code)
                    SELECT tenant_id, id, CAST(:permission AS varchar)
                    FROM role
                    WHERE code = CAST(:role_code AS varchar)
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"permission": permission, "role_code": role_code},
            )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permission
        WHERE role_id IN (
            SELECT id FROM role
            WHERE code IN ('procurement_requests', 'procurement_orders', 'procurement_receive')
        )
        """
    )
    op.execute(
        """
        DELETE FROM user_role
        WHERE role_id IN (
            SELECT id FROM role
            WHERE code IN ('procurement_requests', 'procurement_orders', 'procurement_receive')
        )
        """
    )
    op.execute(
        """
        DELETE FROM role
        WHERE code IN ('procurement_requests', 'procurement_orders', 'procurement_receive')
        """
    )
