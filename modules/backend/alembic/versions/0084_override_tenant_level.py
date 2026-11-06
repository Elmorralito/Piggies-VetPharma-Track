"""Allow tenant-wide values in ``configuration_override``.

Revision ID: 0084_override_tenant_level
Revises: 0083_director_role
Create Date: 2026-11-05 22:10:00.000000

A tenant-level value is just the widest override (``scope_kind = 'tenant'``), so it
gets the same versioning and revoke history as a site, class, or item override and
needs no new column on ``tenant``. Downgrade removes those rows first.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0084_override_tenant_level"
down_revision: str | None = "0083_director_role"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONSTRAINT = "ck_configuration_override_scope_kind"
_TABLE = "configuration_override"


def upgrade() -> None:
    """Widen the scope-kind check to include ``tenant``."""
    op.drop_constraint(_CONSTRAINT, _TABLE, type_="check")
    op.create_check_constraint(_CONSTRAINT, _TABLE, "scope_kind IN ('tenant', 'site', 'item_class', 'item')")


def downgrade() -> None:
    """Drop tenant-level rows and restore the narrower check."""
    op.execute(sa.text(f"DELETE FROM {_TABLE} WHERE scope_kind = 'tenant'"))
    op.drop_constraint(_CONSTRAINT, _TABLE, type_="check")
    op.create_check_constraint(_CONSTRAINT, _TABLE, "scope_kind IN ('site', 'item_class', 'item')")
