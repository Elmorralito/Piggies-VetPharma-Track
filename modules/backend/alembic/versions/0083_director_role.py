"""Seed the built-in ``director`` role for existing tenants.

Revision ID: 0083_director_role
Revises: 0082_insights_config_tables
Create Date: 2026-11-05 21:05:00.000000

Data only (the schema change is the previous revision). New tenants get the role
from tenant bootstrap. The role bundles ``insights.view`` and
``insights.cost.view``; it grants nothing until someone assigns it at a site.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0083_director_role"
down_revision: str | None = "0082_insights_config_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLE_CODE = "director"
_ROLE_NAME = "Director"
_PERMISSIONS = ("insights.view", "insights.cost.view")


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            INSERT INTO role (tenant_id, id, code, name, is_system)
            SELECT t.id, gen_random_uuid(), CAST(:code AS varchar), CAST(:name AS varchar), true
            FROM tenant t
            WHERE NOT EXISTS (
                SELECT 1 FROM role r WHERE r.tenant_id = t.id AND r.code = CAST(:code AS varchar)
            )
            """
        ),
        {"code": _ROLE_CODE, "name": _ROLE_NAME},
    )
    for permission in _PERMISSIONS:
        bind.execute(
            sa.text(
                """
                INSERT INTO role_permission (tenant_id, role_id, permission_code)
                SELECT tenant_id, id, CAST(:permission AS varchar)
                FROM role
                WHERE code = CAST(:code AS varchar)
                ON CONFLICT DO NOTHING
                """
            ),
            {"permission": permission, "code": _ROLE_CODE},
        )


def downgrade() -> None:
    bind = op.get_bind()
    params = {"code": _ROLE_CODE}
    bind.execute(
        sa.text(
            "DELETE FROM role_permission WHERE role_id IN (SELECT id FROM role WHERE code = CAST(:code AS varchar))"
        ),
        params,
    )
    bind.execute(
        sa.text("DELETE FROM user_role WHERE role_id IN (SELECT id FROM role WHERE code = CAST(:code AS varchar))"),
        params,
    )
    bind.execute(sa.text("DELETE FROM role WHERE code = CAST(:code AS varchar)"), params)
