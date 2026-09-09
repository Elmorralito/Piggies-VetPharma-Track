"""FR-2.1 model inventory items and subtype extensions.

Revision ID: 0005_fr21_inventory_items
Revises: 0004_fr14_site_scoped_roles
Create Date: 2026-09-08 17:00:00.000000

Constraint names follow CONSTRAINT_NAMING_CONVENTION on Base.metadata.
``item_class`` immutability is enforced by a BEFORE UPDATE trigger; subtype
rows pin class via composite FKs including ``item_class``. Feed/medical items
require their 1:1 subtype row at commit (deferred constraint triggers); deleting
a subtype while its parent remains is rejected the same way.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_fr21_inventory_items"
down_revision: str | None = "0004_fr14_site_scoped_roles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inventory_item",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("item_class", sa.String(length=32), nullable=False),
        sa.Column("base_uom", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "item_class IN ('feed_ingredient', 'medical_product', 'supply')",
            name="item_class_allowed",
        ),
        sa.CheckConstraint(
            "char_length(trim(base_uom)) > 0",
            name="base_uom_nonempty",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_inventory_item_tenant_tenant_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_inventory_item"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_inventory_item_tenant_id_code"),
        sa.UniqueConstraint(
            "tenant_id",
            "id",
            "item_class",
            name="uq_inventory_item_tenant_id_id_item_class",
        ),
    )

    op.create_table(
        "feed_ingredient",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "item_class",
            sa.String(length=32),
            server_default=sa.text("'feed_ingredient'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "item_class = 'feed_ingredient'",
            name="feed_item_class",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id", "item_class"],
            ["inventory_item.tenant_id", "inventory_item.id", "inventory_item.item_class"],
            name="fk_feed_ingredient_inventory_item_tenant_id_id_item_class",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_feed_ingredient"),
    )

    op.create_table(
        "medical_product",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "item_class",
            sa.String(length=32),
            server_default=sa.text("'medical_product'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "item_class = 'medical_product'",
            name="medical_item_class",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "id", "item_class"],
            ["inventory_item.tenant_id", "inventory_item.id", "inventory_item.item_class"],
            name="fk_medical_product_inventory_item_tenant_id_id_item_class",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_medical_product"),
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_inventory_item_class_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              IF NEW.item_class IS DISTINCT FROM OLD.item_class THEN
                RAISE EXCEPTION
                  'inventory_item.item_class is immutable after create'
                  USING ERRCODE = 'check_violation';
              END IF;
              RETURN NEW;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_inventory_item_immutable_item_class
            BEFORE UPDATE ON inventory_item
            FOR EACH ROW
            EXECUTE FUNCTION prevent_inventory_item_class_mutation()
            """
        )
    )

    # Exactly-one subtype for feed/medical: validate at commit so master+subtype
    # can be inserted (or removed together) in one transaction.
    op.execute(
        sa.text(
            """
            CREATE FUNCTION enforce_inventory_item_subtype_presence()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              IF NEW.item_class = 'feed_ingredient' THEN
                IF NOT EXISTS (
                  SELECT 1 FROM feed_ingredient f
                  WHERE f.tenant_id = NEW.tenant_id AND f.id = NEW.id
                ) THEN
                  RAISE EXCEPTION
                    'feed_ingredient subtype required for inventory_item %',
                    NEW.id
                    USING ERRCODE = 'check_violation';
                END IF;
              ELSIF NEW.item_class = 'medical_product' THEN
                IF NOT EXISTS (
                  SELECT 1 FROM medical_product m
                  WHERE m.tenant_id = NEW.tenant_id AND m.id = NEW.id
                ) THEN
                  RAISE EXCEPTION
                    'medical_product subtype required for inventory_item %',
                    NEW.id
                    USING ERRCODE = 'check_violation';
                END IF;
              END IF;

              RETURN NULL;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE CONSTRAINT TRIGGER trg_inventory_item_require_subtype
            AFTER INSERT OR UPDATE ON inventory_item
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW
            EXECUTE FUNCTION enforce_inventory_item_subtype_presence()
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION enforce_feed_ingredient_retained()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              IF EXISTS (
                SELECT 1 FROM inventory_item i
                WHERE i.tenant_id = OLD.tenant_id
                  AND i.id = OLD.id
                  AND i.item_class = 'feed_ingredient'
              ) AND NOT EXISTS (
                SELECT 1 FROM feed_ingredient f
                WHERE f.tenant_id = OLD.tenant_id AND f.id = OLD.id
              ) THEN
                RAISE EXCEPTION
                  'feed_ingredient subtype required while inventory_item % exists',
                  OLD.id
                  USING ERRCODE = 'check_violation';
              END IF;
              RETURN NULL;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE CONSTRAINT TRIGGER trg_feed_ingredient_retained
            AFTER DELETE ON feed_ingredient
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW
            EXECUTE FUNCTION enforce_feed_ingredient_retained()
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION enforce_medical_product_retained()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              IF EXISTS (
                SELECT 1 FROM inventory_item i
                WHERE i.tenant_id = OLD.tenant_id
                  AND i.id = OLD.id
                  AND i.item_class = 'medical_product'
              ) AND NOT EXISTS (
                SELECT 1 FROM medical_product m
                WHERE m.tenant_id = OLD.tenant_id AND m.id = OLD.id
              ) THEN
                RAISE EXCEPTION
                  'medical_product subtype required while inventory_item % exists',
                  OLD.id
                  USING ERRCODE = 'check_violation';
              END IF;
              RETURN NULL;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE CONSTRAINT TRIGGER trg_medical_product_retained
            AFTER DELETE ON medical_product
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW
            EXECUTE FUNCTION enforce_medical_product_retained()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_medical_product_retained ON medical_product"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS enforce_medical_product_retained()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_feed_ingredient_retained ON feed_ingredient"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS enforce_feed_ingredient_retained()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_inventory_item_require_subtype ON inventory_item"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS enforce_inventory_item_subtype_presence()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_inventory_item_immutable_item_class ON inventory_item"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_inventory_item_class_mutation()"))
    op.drop_table("medical_product")
    op.drop_table("feed_ingredient")
    op.drop_table("inventory_item")
