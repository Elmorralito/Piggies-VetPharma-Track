"""Add preferred supplier and list price on inventory items.

Revision ID: 0035_item_supplier_price
Revises: 0034_ceba_catalog_fields
Create Date: 2026-09-24 01:45:00.000000

Catalog enrichment for CEBA / factura workflows:
- inventory_item.supplier_id (preferred supplier)
- inventory_item.unit_price + currency (reference list price)
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035_item_supplier_price"
down_revision: str | None = "0034_ceba_catalog_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "inventory_item",
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "inventory_item",
        sa.Column("unit_price", sa.Numeric(precision=18, scale=6), nullable=True),
    )
    op.add_column(
        "inventory_item",
        sa.Column("currency", sa.String(length=3), nullable=True),
    )
    op.create_foreign_key(
        "fk_inventory_item_supplier_tenant_id_supplier_id",
        "inventory_item",
        "supplier",
        ["tenant_id", "supplier_id"],
        ["tenant_id", "id"],
    )
    op.create_index(
        "ix_inventory_item_tenant_id_supplier_id",
        "inventory_item",
        ["tenant_id", "supplier_id"],
    )
    op.create_check_constraint(
        "ck_inventory_item_unit_price_non_negative",
        "inventory_item",
        "unit_price IS NULL OR unit_price >= 0",
    )
    op.create_check_constraint(
        "ck_inventory_item_currency_iso4217",
        "inventory_item",
        "currency IS NULL OR (char_length(currency) = 3 AND currency = upper(currency))",
    )
    op.create_check_constraint(
        "ck_inventory_item_price_currency_together",
        "inventory_item",
        "(unit_price IS NULL AND currency IS NULL) OR (unit_price IS NOT NULL AND currency IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_inventory_item_price_currency_together", "inventory_item", type_="check")
    op.drop_constraint("ck_inventory_item_currency_iso4217", "inventory_item", type_="check")
    op.drop_constraint("ck_inventory_item_unit_price_non_negative", "inventory_item", type_="check")
    op.drop_index("ix_inventory_item_tenant_id_supplier_id", table_name="inventory_item")
    op.drop_constraint(
        "fk_inventory_item_supplier_tenant_id_supplier_id",
        "inventory_item",
        type_="foreignkey",
    )
    op.drop_column("inventory_item", "currency")
    op.drop_column("inventory_item", "unit_price")
    op.drop_column("inventory_item", "supplier_id")
