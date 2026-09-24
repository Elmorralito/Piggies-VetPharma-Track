"""Add CEBA catalog enrichment fields and PO invoice reference.

Revision ID: 0034_ceba_catalog_fields
Revises: 0033_more_tenant_module_flags
Create Date: 2026-09-23 20:30:00.000000

Supports Medicamentos CEBA worksheet gaps:
- inventory_item.presentation / stage_applicability / supplier_sku
- medical_product.active_ingredient
- purchase_order.supplier_invoice_ref (factura map)
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034_ceba_catalog_fields"
down_revision: str | None = "0033_more_tenant_module_flags"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "inventory_item",
        sa.Column("presentation", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "inventory_item",
        sa.Column("stage_applicability", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "inventory_item",
        sa.Column("supplier_sku", sa.String(length=64), nullable=True),
    )
    op.create_check_constraint(
        "ck_inventory_item_stage_applicability_allowed",
        "inventory_item",
        "stage_applicability IS NULL OR stage_applicability IN ('ambos', 'ceba', 'cria')",
    )
    op.create_check_constraint(
        "ck_inventory_item_presentation_nonempty",
        "inventory_item",
        "presentation IS NULL OR char_length(trim(presentation)) > 0",
    )
    op.create_check_constraint(
        "ck_inventory_item_supplier_sku_nonempty",
        "inventory_item",
        "supplier_sku IS NULL OR char_length(trim(supplier_sku)) > 0",
    )

    op.add_column(
        "medical_product",
        sa.Column("active_ingredient", sa.String(length=255), nullable=True),
    )
    op.create_check_constraint(
        "ck_medical_product_active_ingredient_nonempty",
        "medical_product",
        "active_ingredient IS NULL OR char_length(trim(active_ingredient)) > 0",
    )

    op.add_column(
        "purchase_order",
        sa.Column("supplier_invoice_ref", sa.String(length=128), nullable=True),
    )
    op.create_check_constraint(
        "ck_purchase_order_supplier_invoice_ref_nonempty",
        "purchase_order",
        "supplier_invoice_ref IS NULL OR char_length(trim(supplier_invoice_ref)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_purchase_order_supplier_invoice_ref_nonempty",
        "purchase_order",
        type_="check",
    )
    op.drop_column("purchase_order", "supplier_invoice_ref")

    op.drop_constraint(
        "ck_medical_product_active_ingredient_nonempty",
        "medical_product",
        type_="check",
    )
    op.drop_column("medical_product", "active_ingredient")

    op.drop_constraint(
        "ck_inventory_item_supplier_sku_nonempty",
        "inventory_item",
        type_="check",
    )
    op.drop_constraint(
        "ck_inventory_item_presentation_nonempty",
        "inventory_item",
        type_="check",
    )
    op.drop_constraint(
        "ck_inventory_item_stage_applicability_allowed",
        "inventory_item",
        type_="check",
    )
    op.drop_column("inventory_item", "supplier_sku")
    op.drop_column("inventory_item", "stage_applicability")
    op.drop_column("inventory_item", "presentation")
