"""Introduce reference_product and link inventory_item as supplier offer.

Revision ID: 0036_reference_product
Revises: 0035_item_supplier_price
Create Date: 2026-09-24 02:00:00.000000

Separates canonical product identity from stockable/orderable items:
- reference_product holds shared product attrs (+ medical fields)
- inventory_item.reference_product_id links a supplier offer / stock SKU
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036_reference_product"
down_revision: str | None = "0035_item_supplier_price"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reference_product",
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("id", sa.Uuid(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("item_class", sa.String(length=32), nullable=False),
        sa.Column("base_uom", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("presentation", sa.String(length=64), nullable=True),
        sa.Column("stage_applicability", sa.String(length=16), nullable=True),
        sa.Column("requires_vfd", sa.Boolean(), nullable=True),
        sa.Column("withdrawal_days", sa.Integer(), nullable=True),
        sa.Column("storage_condition", sa.String(length=64), nullable=True),
        sa.Column("controlled_schedule", sa.String(length=64), nullable=True),
        sa.Column("active_ingredient", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "code"),
        sa.CheckConstraint(
            "item_class IN ('feed_ingredient', 'medical_product', 'supply')",
            name="item_class_allowed",
        ),
        sa.CheckConstraint(
            "char_length(trim(base_uom)) > 0",
            name="base_uom_nonempty",
        ),
        sa.CheckConstraint(
            "stage_applicability IS NULL OR stage_applicability IN ('ambos', 'ceba', 'cria')",
            name="stage_applicability_allowed",
        ),
        sa.CheckConstraint(
            "presentation IS NULL OR char_length(trim(presentation)) > 0",
            name="presentation_nonempty",
        ),
        sa.CheckConstraint(
            "active_ingredient IS NULL OR char_length(trim(active_ingredient)) > 0",
            name="active_ingredient_nonempty",
        ),
        sa.CheckConstraint(
            "withdrawal_days IS NULL OR withdrawal_days >= 0",
            name="withdrawal_days_nonnegative",
        ),
        sa.CheckConstraint(
            "storage_condition IS NULL OR storage_condition IN ('ambient', 'refrigerated', 'frozen')",
            name="storage_condition_allowed",
        ),
        sa.CheckConstraint(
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
            ")",
            name="medical_fields",
        ),
    )
    op.create_index(
        "ix_reference_product_tenant_id_active",
        "reference_product",
        ["tenant_id"],
        postgresql_where=sa.text("is_active"),
    )

    op.add_column(
        "inventory_item",
        sa.Column("reference_product_id", sa.Uuid(as_uuid=True), nullable=True),
    )

    # Backfill one reference_product per existing inventory_item.
    op.execute(
        """
        INSERT INTO reference_product (
            tenant_id, id, code, name, item_class, base_uom, is_active,
            presentation, stage_applicability,
            requires_vfd, withdrawal_days, storage_condition, controlled_schedule, active_ingredient
        )
        SELECT
            i.tenant_id,
            i.id,
            i.code,
            i.name,
            i.item_class,
            i.base_uom,
            i.is_active,
            i.presentation,
            i.stage_applicability,
            mp.requires_vfd,
            mp.withdrawal_days,
            mp.storage_condition,
            mp.controlled_schedule,
            mp.active_ingredient
        FROM inventory_item i
        LEFT JOIN medical_product mp
          ON mp.tenant_id = i.tenant_id AND mp.id = i.id
        """
    )
    op.execute(
        """
        UPDATE inventory_item
        SET reference_product_id = id
        WHERE reference_product_id IS NULL
        """
    )
    # inventory_item has BEFORE UPDATE triggers; flush pending events before ALTER.
    op.execute("SET CONSTRAINTS ALL IMMEDIATE")
    with op.get_context().autocommit_block():
        op.execute("ALTER TABLE inventory_item ALTER COLUMN reference_product_id SET NOT NULL")
    op.create_foreign_key(
        "fk_inventory_item_reference_product_tenant_id_id",
        "inventory_item",
        "reference_product",
        ["tenant_id", "reference_product_id"],
        ["tenant_id", "id"],
    )
    op.create_index(
        "ix_inventory_item_tenant_id_reference_product_id",
        "inventory_item",
        ["tenant_id", "reference_product_id"],
    )
    op.create_index(
        "ux_inventory_item_tenant_product_supplier",
        "inventory_item",
        ["tenant_id", "reference_product_id", "supplier_id"],
        unique=True,
        postgresql_where=sa.text("supplier_id IS NOT NULL AND is_active"),
    )

    # Test / legacy inserts that omit reference_product_id still work: BEFORE INSERT
    # fills the FK and creates a 1:1 product when needed (constraints checked after).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION inventory_item_ensure_reference_product()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
          IF NEW.reference_product_id IS NULL THEN
            INSERT INTO reference_product (
              tenant_id, id, code, name, item_class, base_uom, is_active,
              presentation, stage_applicability
            ) VALUES (
              NEW.tenant_id, NEW.id, NEW.code, NEW.name, NEW.item_class, NEW.base_uom,
              COALESCE(NEW.is_active, true),
              NEW.presentation, NEW.stage_applicability
            )
            ON CONFLICT (tenant_id, id) DO NOTHING;
            NEW.reference_product_id := NEW.id;
          END IF;
          RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_inventory_item_ensure_reference_product
        BEFORE INSERT ON inventory_item
        FOR EACH ROW
        EXECUTE FUNCTION inventory_item_ensure_reference_product();
        """
    )

    # Products auto-created above for medical items start with NULL medical fields
    # (the medical_product row is inserted after inventory_item); fill them once it lands.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION medical_product_sync_reference_product()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
          UPDATE reference_product rp
          SET requires_vfd = NEW.requires_vfd,
              withdrawal_days = NEW.withdrawal_days,
              storage_condition = NEW.storage_condition,
              controlled_schedule = NEW.controlled_schedule,
              active_ingredient = NEW.active_ingredient
          FROM inventory_item i
          WHERE i.tenant_id = NEW.tenant_id
            AND i.id = NEW.id
            AND rp.tenant_id = i.tenant_id
            AND rp.id = i.reference_product_id
            AND rp.requires_vfd IS NULL;
          RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_medical_product_sync_reference_product
        AFTER INSERT ON medical_product
        FOR EACH ROW
        EXECUTE FUNCTION medical_product_sync_reference_product();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_medical_product_sync_reference_product ON medical_product")
    op.execute("DROP FUNCTION IF EXISTS medical_product_sync_reference_product()")
    op.execute("DROP TRIGGER IF EXISTS trg_inventory_item_ensure_reference_product ON inventory_item")
    op.execute("DROP FUNCTION IF EXISTS inventory_item_ensure_reference_product()")
    op.drop_index("ux_inventory_item_tenant_product_supplier", table_name="inventory_item")
    op.drop_index("ix_inventory_item_tenant_id_reference_product_id", table_name="inventory_item")
    op.drop_constraint(
        "fk_inventory_item_reference_product_tenant_id_id",
        "inventory_item",
        type_="foreignkey",
    )
    op.drop_column("inventory_item", "reference_product_id")
    op.drop_index("ix_reference_product_tenant_id_active", table_name="reference_product")
    op.drop_table("reference_product")
