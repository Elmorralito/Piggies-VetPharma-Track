"""FR-2.4 soft-deactivate inventory items.

Revision ID: 0008_fr24_soft_deactivate_items
Revises: 0007_fr23_uom_conversions
Create Date: 2026-09-10 21:00:00.000000

Hard DELETE on ``inventory_item`` is rejected so product identity remains
stable for historical ledger and audit reads. Retirement is ``is_active =
false``. A partial index on active rows supports default active-list queries.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_fr24_soft_deactivate_items"
down_revision: str | None = "0007_fr23_uom_conversions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_inventory_item_tenant_id_active",
        "inventory_item",
        ["tenant_id"],
        unique=False,
        postgresql_where=sa.text("is_active"),
    )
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


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_inventory_item_no_hard_delete ON inventory_item"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_inventory_item_hard_delete()"))
    op.drop_index(
        "ix_inventory_item_tenant_id_active",
        table_name="inventory_item",
        postgresql_where=sa.text("is_active"),
    )
