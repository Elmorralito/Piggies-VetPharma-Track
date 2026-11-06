"""Purchase request lines store reference product; item chosen at convert.

Revision ID: 0063_pr_line_product
Revises: 0062_supervised_supply
Create Date: 2026-10-28 15:00:00.000000

Farm managers request a product + qty; the orders role resolves the
supplier inventory item when converting to a PO.

Legacy lines whose inventory_item.reference_product_id is NULL get a
per-tenant inactive fallback product so NOT NULL never fails the upgrade.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0063_pr_line_product"
down_revision: str | None = "0062_supervised_supply"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FALLBACK_CODE = "__legacy_unlinked_pr__"
_FALLBACK_NAME = "Legacy unlinked purchase-request product"


def upgrade() -> None:
    op.add_column(
        "purchase_request_line",
        sa.Column("reference_product_id", sa.Uuid(), nullable=True),
    )
    op.execute(
        """
        UPDATE purchase_request_line AS prl
        SET reference_product_id = ii.reference_product_id
        FROM inventory_item AS ii
        WHERE ii.tenant_id = prl.tenant_id
          AND ii.id = prl.item_id
          AND prl.reference_product_id IS NULL
          AND ii.reference_product_id IS NOT NULL
        """
    )
    # One inactive fallback product per tenant that still has orphan lines.
    op.execute(
        f"""
        INSERT INTO reference_product (
            tenant_id, id, code, name, item_class, base_uom, is_active
        )
        SELECT
            orphan.tenant_id,
            gen_random_uuid(),
            '{_FALLBACK_CODE}',
            '{_FALLBACK_NAME}',
            'supply',
            COALESCE(NULLIF(trim(orphan.qty_uom), ''), 'unit'),
            false
        FROM (
            SELECT DISTINCT ON (prl.tenant_id)
                prl.tenant_id,
                prl.qty_uom
            FROM purchase_request_line AS prl
            WHERE prl.reference_product_id IS NULL
            ORDER BY prl.tenant_id, prl.line_number
        ) AS orphan
        WHERE NOT EXISTS (
            SELECT 1
            FROM reference_product AS rp
            WHERE rp.tenant_id = orphan.tenant_id
              AND rp.code = '{_FALLBACK_CODE}'
        )
        """
    )
    op.execute(
        f"""
        UPDATE purchase_request_line AS prl
        SET reference_product_id = rp.id
        FROM reference_product AS rp
        WHERE prl.reference_product_id IS NULL
          AND rp.tenant_id = prl.tenant_id
          AND rp.code = '{_FALLBACK_CODE}'
        """
    )
    op.alter_column(
        "purchase_request_line",
        "reference_product_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )
    op.create_foreign_key(
        "fk_purchase_request_line_product",
        "purchase_request_line",
        "reference_product",
        ["tenant_id", "reference_product_id"],
        ["tenant_id", "id"],
    )
    op.create_index(
        "ix_purchase_request_line_product",
        "purchase_request_line",
        ["tenant_id", "reference_product_id"],
    )
    op.alter_column(
        "purchase_request_line",
        "item_id",
        existing_type=sa.Uuid(),
        nullable=True,
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM purchase_request_line
        WHERE item_id IS NULL
        """
    )
    op.alter_column(
        "purchase_request_line",
        "item_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )
    op.drop_index("ix_purchase_request_line_product", table_name="purchase_request_line")
    op.drop_constraint(
        "fk_purchase_request_line_product",
        "purchase_request_line",
        type_="foreignkey",
    )
    op.drop_column("purchase_request_line", "reference_product_id")
    op.execute(
        f"""
        DELETE FROM reference_product
        WHERE code = '{_FALLBACK_CODE}'
        """
    )
