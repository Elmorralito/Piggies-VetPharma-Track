"""FR-1.4 enforce farm- and site-scoped roles.

Revision ID: 0004_fr14_site_scoped_roles
Revises: 0003_fr13_location_hierarchy
Create Date: 2026-09-08 15:40:00.000000

Product language uses "farm/site"; the physical ownership node is ``site``.
Alters ``user_role`` in place (no DROP TABLE) so the table identity and
existing FK names stay stable. Unscoped legacy rows cannot satisfy FR-1.4 and
are cleared before ``site_id`` becomes NOT NULL.
Constraint names follow CONSTRAINT_NAMING_CONVENTION on Base.metadata.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_fr14_site_scoped_roles"
down_revision: str | None = "0003_fr13_location_hierarchy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Legacy tenant-wide assignments have no farm/site mapping; clear them so
    # site_id can be required without inventing incorrect scopes.
    op.execute(sa.text("DELETE FROM user_role"))

    op.drop_constraint("pk_user_role", "user_role", type_="primary")
    op.add_column("user_role", sa.Column("site_id", sa.Uuid(), nullable=False))
    op.create_foreign_key(
        "fk_user_role_site_tenant_id_site_id",
        "user_role",
        "site",
        ["tenant_id", "site_id"],
        ["tenant_id", "id"],
    )
    op.create_primary_key(
        "pk_user_role",
        "user_role",
        ["tenant_id", "user_id", "role_id", "site_id"],
    )
    op.create_index(
        "ix_user_role_tenant_id_site_id",
        "user_role",
        ["tenant_id", "site_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_user_role_tenant_id_site_id", table_name="user_role")
    op.drop_constraint("pk_user_role", "user_role", type_="primary")
    op.drop_constraint("fk_user_role_site_tenant_id_site_id", "user_role", type_="foreignkey")
    op.drop_column("user_role", "site_id")
    op.create_primary_key(
        "pk_user_role",
        "user_role",
        ["tenant_id", "user_id", "role_id"],
    )
