"""Allow hard-delete of unused inventory items.

Revision ID: 0091_unused_catalog_delete
Revises: 0090_insights_phase7
Create Date: 2026-11-15 18:50:00.000000

FR-2.4 still forbids deleting items that appear in ledger, lots, orders, or
other dependents. Unused rows (mistakes, never referenced) may be removed so
they do not occupy the catalog forever. Application code checks dependents
before DELETE; foreign keys remain the last line of defense.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0091_unused_catalog_delete"
down_revision: str | None = "0090_insights_phase7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_inventory_item_no_hard_delete ON inventory_item"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_inventory_item_hard_delete()"))


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_inventory_item_hard_delete()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              RAISE EXCEPTION
                'inventory_item rows cannot be hard-deleted; set is_active = false'
                USING ERRCODE = 'check_violation';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_inventory_item_no_hard_delete
            BEFORE DELETE ON inventory_item
            FOR EACH ROW
            EXECUTE FUNCTION prevent_inventory_item_hard_delete()
            """
        )
    )
