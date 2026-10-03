"""Role permission catalog and custom roles.

Revision ID: 0050_role_permissions
Revises: 0049_receipt_evidence_review
Create Date: 2026-10-02 22:40:00.000000

Stores the capabilities bundled into each role. Built-in roles are marked
``is_system`` and seeded from the domain catalog so grants keep their current
reach. Custom roles are rows with ``is_system = false``.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from piggies_vetpharma_track.domain.identity.permissions import BUILTIN_ROLE_PERMISSIONS

revision: str = "0050_role_permissions"
down_revision: str | None = "0049_receipt_evidence_review"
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
    op.add_column(
        "role",
        sa.Column("is_system", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.execute(
        sa.text(
            """
            UPDATE role
            SET is_system = true
            WHERE code IN ('inventory_manager', 'approver', 'veterinarian', 'tenant_admin')
            """
        )
    )
    op.create_table(
        "role_permission",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_code", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["role.tenant_id", "role.id"],
            name="fk_role_permission_role",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "role_id", "permission_code", name="pk_role_permission"),
    )
    _enable_rls("role_permission")
    bind = op.get_bind()
    for role_code, permissions in BUILTIN_ROLE_PERMISSIONS.items():
        for permission in sorted(permissions):
            bind.execute(
                sa.text(
                    """
                    INSERT INTO role_permission (tenant_id, role_id, permission_code)
                    SELECT tenant_id, id, :permission
                    FROM role
                    WHERE code = :role_code
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"permission": permission, "role_code": role_code},
            )


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS tenant_isolation ON "role_permission"')
    op.drop_table("role_permission")
    op.drop_column("role", "is_system")
