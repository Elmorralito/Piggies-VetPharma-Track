"""Add supervised_supply item class (active ingredient + optional VFD).

Revision ID: 0062_supervised_supply
Revises: 0061_ref_product_uq_name
Create Date: 2026-10-28 20:00:00.000000

Widens ``item_class_allowed`` on reference_product and inventory_item, and
relaxes ``medical_fields`` so supervised supplies may store ``requires_vfd``
and ``active_ingredient`` without full medical withdrawal/storage attrs.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0062_supervised_supply"
down_revision: str | None = "0061_ref_product_uq_name"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ITEM_CLASS_ALLOWED = "item_class IN ('feed_ingredient', 'medical_product', 'supply', 'supervised_supply')"
_ITEM_CLASS_ALLOWED_OLD = "item_class IN ('feed_ingredient', 'medical_product', 'supply')"

_MEDICAL_FIELDS = (
    "("
    "  item_class NOT IN ('medical_product', 'supervised_supply')"
    "  AND requires_vfd IS NULL"
    "  AND withdrawal_days IS NULL"
    "  AND storage_condition IS NULL"
    "  AND controlled_schedule IS NULL"
    "  AND active_ingredient IS NULL"
    ") OR ("
    "  item_class = 'medical_product'"
    "  AND ("
    "    (requires_vfd IS NOT NULL AND withdrawal_days IS NOT NULL AND storage_condition IS NOT NULL)"
    "    OR (requires_vfd IS NULL AND withdrawal_days IS NULL AND storage_condition IS NULL)"
    "  )"
    ") OR ("
    "  item_class = 'supervised_supply'"
    "  AND withdrawal_days IS NULL"
    "  AND storage_condition IS NULL"
    "  AND controlled_schedule IS NULL"
    ")"
)

_MEDICAL_FIELDS_OLD = (
    "("
    "  item_class <> 'medical_product'"
    "  AND requires_vfd IS NULL"
    "  AND withdrawal_days IS NULL"
    "  AND storage_condition IS NULL"
    "  AND controlled_schedule IS NULL"
    "  AND active_ingredient IS NULL"
    ") OR ("
    "  item_class = 'medical_product'"
    "  AND ("
    "    (requires_vfd IS NOT NULL AND withdrawal_days IS NOT NULL AND storage_condition IS NOT NULL)"
    "    OR (requires_vfd IS NULL AND withdrawal_days IS NULL AND storage_condition IS NULL)"
    "  )"
    ")"
)


def _drop_check(table: str, *names: str) -> None:
    """Drop check constraints by any historical naming (convention may double-prefix)."""
    for name in names:
        op.execute(sa.text(f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{name}"'))


def upgrade() -> None:
    _drop_check(
        "reference_product",
        "item_class_allowed",
        "ck_reference_product_item_class_allowed",
        "ck_reference_product_ck_reference_product_item_class_allowed",
    )
    op.create_check_constraint("item_class_allowed", "reference_product", _ITEM_CLASS_ALLOWED)

    _drop_check(
        "reference_product",
        "medical_fields",
        "ck_reference_product_medical_fields",
        "ck_reference_product_ck_reference_product_medical_fields",
    )
    op.create_check_constraint("medical_fields", "reference_product", _MEDICAL_FIELDS)

    _drop_check(
        "inventory_item",
        "item_class_allowed",
        "ck_inventory_item_item_class_allowed",
        "ck_inventory_item_ck_inventory_item_item_class_allowed",
    )
    op.create_check_constraint("item_class_allowed", "inventory_item", _ITEM_CLASS_ALLOWED)


def downgrade() -> None:
    op.execute(sa.text("UPDATE inventory_item SET item_class = 'supply' WHERE item_class = 'supervised_supply'"))
    op.execute(
        sa.text(
            """
            UPDATE reference_product
            SET item_class = 'supply',
                requires_vfd = NULL,
                active_ingredient = NULL
            WHERE item_class = 'supervised_supply'
            """
        )
    )

    _drop_check(
        "inventory_item",
        "item_class_allowed",
        "ck_inventory_item_item_class_allowed",
        "ck_inventory_item_ck_inventory_item_item_class_allowed",
    )
    op.create_check_constraint("item_class_allowed", "inventory_item", _ITEM_CLASS_ALLOWED_OLD)

    _drop_check(
        "reference_product",
        "medical_fields",
        "ck_reference_product_medical_fields",
        "ck_reference_product_ck_reference_product_medical_fields",
    )
    op.create_check_constraint("medical_fields", "reference_product", _MEDICAL_FIELDS_OLD)

    _drop_check(
        "reference_product",
        "item_class_allowed",
        "ck_reference_product_item_class_allowed",
        "ck_reference_product_ck_reference_product_item_class_allowed",
    )
    op.create_check_constraint("item_class_allowed", "reference_product", _ITEM_CLASS_ALLOWED_OLD)
