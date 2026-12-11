"""Tenant-owned inventory items, subtypes, and UoM conversions (FR-2.1–2.4).

``inventory_item`` is the canonical product master. ``feed_ingredient`` and
``medical_product`` share the item primary key and pin ``item_class`` through a
composite FK so a subtype cannot attach to the wrong class. Feed/medical masters
require their subtype row at commit (deferred constraint triggers). Class
mutation is blocked at the database; reclassification is deactivate+create, not
an in-place update.

``medical_product`` stores regulated attributes used by VFD gating and
withdrawal derivation (FR-2.2). Per the source ERD: ``storage_condition`` is a
closed enum; ``controlled_schedule`` is nullable free text.

``uom_conversion`` stores directional from→to factors (FR-2.3). ``item_id`` NULL
is a universal (tenant-wide) factor; a non-null ``item_id`` overrides the same
pair for that item. Factors are not assumed invertible. Ledger rows will
snapshot the factor used at write time (FR-4.x / invariant 15).

Hard DELETE of ``inventory_item`` is rejected (FR-2.4); retire with
``is_active = false``. Active-list queries default to active rows via the
catalog repository; get-by-id remains available for audit of deactivated items.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    column,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPERVISED_SUPPLY,
    ITEM_CLASS_SUPPLY,
    STORAGE_CONDITIONS,
)
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.compliance import Vfd
    from piggies_vetpharma_track.infrastructure.persistence.models.counts import InventoryCountLine
    from piggies_vetpharma_track.infrastructure.persistence.models.feed_mill import RationLine
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
    from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
        PurchaseOrderLine,
        Supplier,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import StockPolicy
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
    from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer

_ITEM_CLASS_CHECK = (
    "item_class IN ("
    f"'{ITEM_CLASS_FEED_INGREDIENT}', '{ITEM_CLASS_MEDICAL_PRODUCT}', "
    f"'{ITEM_CLASS_SUPPLY}', '{ITEM_CLASS_SUPERVISED_SUPPLY}'"
    ")"
)
_MEDICAL_FIELDS_CHECK = (
    "("
    f"  item_class NOT IN ('{ITEM_CLASS_MEDICAL_PRODUCT}', '{ITEM_CLASS_SUPERVISED_SUPPLY}')"
    "  AND requires_vfd IS NULL"
    "  AND withdrawal_days IS NULL"
    "  AND storage_condition IS NULL"
    "  AND controlled_schedule IS NULL"
    "  AND active_ingredient IS NULL"
    ") OR ("
    f"  item_class = '{ITEM_CLASS_MEDICAL_PRODUCT}'"
    "  AND ("
    "    (requires_vfd IS NOT NULL AND withdrawal_days IS NOT NULL AND storage_condition IS NOT NULL)"
    "    OR (requires_vfd IS NULL AND withdrawal_days IS NULL AND storage_condition IS NULL)"
    "  )"
    ") OR ("
    f"  item_class = '{ITEM_CLASS_SUPERVISED_SUPPLY}'"
    "  AND withdrawal_days IS NULL"
    "  AND storage_condition IS NULL"
    "  AND controlled_schedule IS NULL"
    ")"
)
_STORAGE_CONDITION_CHECK = (
    "storage_condition IN (" + ", ".join(f"'{value}'" for value in sorted(STORAGE_CONDITIONS)) + ")"
)


class ReferenceProduct(TimestampMixin, Base):
    """Canonical product identity shared across supplier offers / stock SKUs."""

    __tablename__ = "reference_product"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "code"),
        # Strict unique name per tenant (incl. inactive), case-insensitive after trim —
        # same lifetime rule as code uniqueness for inventory history integrity.
        Index(
            "uq_reference_product_tenant_id_lower_name",
            "tenant_id",
            func.lower(func.btrim(column("name"))),
            unique=True,
        ),
        CheckConstraint(_ITEM_CLASS_CHECK, name="item_class_allowed"),
        CheckConstraint("char_length(trim(base_uom)) > 0", name="base_uom_nonempty"),
        CheckConstraint(
            "stage_applicability IS NULL OR char_length(trim(stage_applicability)) > 0",
            name="stage_applicability_nonempty",
        ),
        CheckConstraint(
            "presentation IS NULL OR char_length(trim(presentation)) > 0",
            name="presentation_nonempty",
        ),
        CheckConstraint(
            "characteristics IS NULL OR char_length(trim(characteristics)) > 0",
            name="characteristics_nonempty",
        ),
        CheckConstraint(
            "how_to_apply IS NULL OR char_length(trim(how_to_apply)) > 0",
            name="how_to_apply_nonempty",
        ),
        CheckConstraint(
            "warnings IS NULL OR char_length(trim(warnings)) > 0",
            name="warnings_nonempty",
        ),
        CheckConstraint(
            "active_ingredient IS NULL OR char_length(trim(active_ingredient)) > 0",
            name="active_ingredient_nonempty",
        ),
        CheckConstraint(
            "withdrawal_days IS NULL OR withdrawal_days >= 0",
            name="withdrawal_days_nonnegative",
        ),
        CheckConstraint(
            "storage_condition IS NULL OR " + _STORAGE_CONDITION_CHECK,
            name="storage_condition_allowed",
        ),
        CheckConstraint(_MEDICAL_FIELDS_CHECK, name="medical_fields"),
        CheckConstraint(
            "bulk_density IS NULL OR bulk_density > 0",
            name="bulk_density_positive",
        ),
        CheckConstraint(
            f"bulk_density IS NULL OR item_class = '{ITEM_CLASS_FEED_INGREDIENT}'",
            name="bulk_density_feed_only",
        ),
        Index(
            "ix_reference_product_tenant_id_active",
            "tenant_id",
            postgresql_where=text("is_active"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    item_class: Mapped[str] = mapped_column(String(32), nullable=False)
    base_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    presentation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stage_applicability: Mapped[str | None] = mapped_column(String(32), nullable=True)
    characteristics: Mapped[str | None] = mapped_column(Text, nullable=True)
    how_to_apply: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings: Mapped[str | None] = mapped_column(Text, nullable=True)
    bulk_density: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    requires_vfd: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    withdrawal_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    storage_condition: Mapped[str | None] = mapped_column(String(64), nullable=True)
    controlled_schedule: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active_ingredient: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=func.now(),
    )

    tenant: Mapped[Tenant] = relationship(back_populates="reference_products")
    inventory_items: Mapped[list[InventoryItem]] = relationship(back_populates="reference_product")
    tags: Mapped[list[ReferenceProductTag]] = relationship(
        back_populates="reference_product",
        cascade="all, delete-orphan",
    )


class ReferenceProductTag(Base):
    """Free-form label attached to a reference product (filterable / searchable)."""

    __tablename__ = "reference_product_tag"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "reference_product_id"],
            ["reference_product.tenant_id", "reference_product.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "char_length(btrim(tag)) > 0 AND tag = lower(btrim(tag)) AND tag !~ '[[:space:]]{2,}'",
            name="normalized",
        ),
        Index("ix_reference_product_tag_tenant_tag", "tenant_id", "tag"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    reference_product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    tag: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )

    reference_product: Mapped[ReferenceProduct] = relationship(back_populates="tags")


class InventoryItem(TimestampMixin, Base):
    """Stockable / orderable SKU — typically a supplier offer of a reference product."""

    __tablename__ = "inventory_item"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "code"),
        # Enables subtype FKs that pin (tenant_id, id, item_class) together.
        UniqueConstraint("tenant_id", "id", "item_class"),
        CheckConstraint(_ITEM_CLASS_CHECK, name="item_class_allowed"),
        CheckConstraint("char_length(trim(base_uom)) > 0", name="base_uom_nonempty"),
        CheckConstraint(
            "stage_applicability IS NULL OR char_length(trim(stage_applicability)) > 0",
            name="stage_applicability_nonempty",
        ),
        CheckConstraint(
            "presentation IS NULL OR char_length(trim(presentation)) > 0",
            name="presentation_nonempty",
        ),
        CheckConstraint(
            "supplier_sku IS NULL OR char_length(trim(supplier_sku)) > 0",
            name="supplier_sku_nonempty",
        ),
        CheckConstraint(
            "unit_price IS NULL OR unit_price >= 0",
            name="unit_price_non_negative",
        ),
        CheckConstraint(
            "iva_percent IS NULL OR (iva_percent >= 0 AND iva_percent <= 100)",
            name="iva_percent_range",
        ),
        CheckConstraint(
            "currency IS NULL OR (char_length(currency) = 3 AND currency = upper(currency))",
            name="currency_iso4217",
        ),
        CheckConstraint(
            "(unit_price IS NULL AND currency IS NULL) OR (unit_price IS NOT NULL AND currency IS NOT NULL)",
            name="price_currency_together",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
            name="fk_inventory_item_supplier_tenant_id_supplier_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reference_product_id"],
            ["reference_product.tenant_id", "reference_product.id"],
            name="fk_inventory_item_reference_product_tenant_id_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_inventory_item_created_by",
        ),
        Index("ix_inventory_item_tenant_id_supplier_id", "tenant_id", "supplier_id"),
        Index(
            "ix_inventory_item_tenant_id_reference_product_id",
            "tenant_id",
            "reference_product_id",
        ),
        Index(
            "ix_inventory_item_tenant_id_created_by_user_id",
            "tenant_id",
            "created_by_user_id",
        ),
        Index(
            "ix_inventory_item_tenant_id_active",
            "tenant_id",
            postgresql_where=text("is_active"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    item_class: Mapped[str] = mapped_column(String(32), nullable=False)
    base_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    presentation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stage_applicability: Mapped[str | None] = mapped_column(String(32), nullable=True)
    supplier_sku: Mapped[str | None] = mapped_column(String(64), nullable=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    iva_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    reference_product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=func.now(),
    )

    tenant: Mapped[Tenant] = relationship(back_populates="inventory_items")
    reference_product: Mapped[ReferenceProduct] = relationship(back_populates="inventory_items")
    supplier: Mapped[Supplier | None] = relationship(back_populates="inventory_items")
    feed_ingredient: Mapped[FeedIngredient | None] = relationship(
        back_populates="inventory_item",
        uselist=False,
    )
    medical_product: Mapped[MedicalProduct | None] = relationship(
        back_populates="inventory_item",
        uselist=False,
    )
    uom_conversions: Mapped[list[UomConversion]] = relationship(
        back_populates="inventory_item",
        overlaps="tenant,uom_conversions",
    )
    purchase_order_lines: Mapped[list[PurchaseOrderLine]] = relationship(
        back_populates="inventory_item",
    )
    inventory_lots: Mapped[list[InventoryLot]] = relationship(back_populates="inventory_item")
    input_transactions: Mapped[list[InputTransaction]] = relationship(
        back_populates="inventory_item",
    )
    stock_transfers: Mapped[list[StockTransfer]] = relationship(back_populates="inventory_item")
    inventory_count_lines: Mapped[list[InventoryCountLine]] = relationship(
        back_populates="inventory_item",
    )
    stock_policies: Mapped[list[StockPolicy]] = relationship(back_populates="inventory_item")
    vfds: Mapped[list[Vfd]] = relationship(back_populates="inventory_item")


class FeedIngredient(TimestampMixin, Base):
    """1:1 feed subtype extension of an inventory item."""

    __tablename__ = "feed_ingredient"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "id", "item_class"],
            ["inventory_item.tenant_id", "inventory_item.id", "inventory_item.item_class"],
        ),
        CheckConstraint(
            f"item_class = '{ITEM_CLASS_FEED_INGREDIENT}'",
            name="feed_item_class",
        ),
        CheckConstraint(
            "sack_weight IS NULL OR sack_weight > 0",
            name="sack_weight_positive",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    item_class: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text(f"'{ITEM_CLASS_FEED_INGREDIENT}'"),
    )
    sack_weight: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)

    inventory_item: Mapped[InventoryItem] = relationship(back_populates="feed_ingredient")
    ration_lines: Mapped[list[RationLine]] = relationship(back_populates="feed_ingredient")


class MedicalProduct(TimestampMixin, Base):
    """1:1 medical subtype with regulated VFD/withdrawal/storage attributes."""

    __tablename__ = "medical_product"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "id", "item_class"],
            ["inventory_item.tenant_id", "inventory_item.id", "inventory_item.item_class"],
        ),
        CheckConstraint(
            f"item_class = '{ITEM_CLASS_MEDICAL_PRODUCT}'",
            name="medical_item_class",
        ),
        CheckConstraint("withdrawal_days >= 0", name="withdrawal_days_nonnegative"),
        CheckConstraint(_STORAGE_CONDITION_CHECK, name="storage_condition_allowed"),
        CheckConstraint(
            "controlled_schedule IS NULL OR char_length(trim(controlled_schedule)) > 0",
            name="controlled_schedule_nonempty",
        ),
        CheckConstraint(
            "active_ingredient IS NULL OR char_length(trim(active_ingredient)) > 0",
            name="active_ingredient_nonempty",
        ),
        Index(
            "ix_medical_product_tenant_id_requires_vfd",
            "tenant_id",
            postgresql_where=text("requires_vfd"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    item_class: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text(f"'{ITEM_CLASS_MEDICAL_PRODUCT}'"),
    )
    # No permanent server defaults: callers must supply regulatory facts explicitly.
    requires_vfd: Mapped[bool] = mapped_column(Boolean, nullable=False)
    withdrawal_days: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_condition: Mapped[str] = mapped_column(String(32), nullable=False)
    controlled_schedule: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active_ingredient: Mapped[str | None] = mapped_column(String(255), nullable=True)

    inventory_item: Mapped[InventoryItem] = relationship(back_populates="medical_product")


class UomConversion(TimestampMixin, Base):
    """Directional unit conversion factor — universal or item-scoped (FR-2.3)."""

    __tablename__ = "uom_conversion"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        # MATCH SIMPLE: when item_id is NULL (universal), the FK is not checked.
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
        ),
        CheckConstraint("char_length(trim(from_uom)) > 0", name="from_uom_nonempty"),
        CheckConstraint("char_length(trim(to_uom)) > 0", name="to_uom_nonempty"),
        CheckConstraint("from_uom <> to_uom", name="from_to_uom_distinct"),
        CheckConstraint("factor > 0", name="factor_positive"),
        Index(
            "uq_uom_conversion_tenant_universal_pair",
            "tenant_id",
            "from_uom",
            "to_uom",
            unique=True,
            postgresql_where=text("item_id IS NULL"),
        ),
        Index(
            "uq_uom_conversion_tenant_item_pair",
            "tenant_id",
            "item_id",
            "from_uom",
            "to_uom",
            unique=True,
            postgresql_where=text("item_id IS NOT NULL"),
        ),
        Index("ix_uom_conversion_tenant_id_item_id", "tenant_id", "item_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    from_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    to_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    factor: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)

    tenant: Mapped[Tenant] = relationship(
        back_populates="uom_conversions",
        overlaps="uom_conversions",
    )
    inventory_item: Mapped[InventoryItem | None] = relationship(
        back_populates="uom_conversions",
        overlaps="tenant",
    )


class UomType(TimestampMixin, Base):
    """Tenant-owned unit-of-measure dimension/type (mass, dose, …)."""

    __tablename__ = "uom_type"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "code"),
        CheckConstraint("char_length(trim(code)) > 0", name="uom_type_code_nonempty"),
        CheckConstraint("char_length(trim(name)) > 0", name="uom_type_name_nonempty"),
        CheckConstraint(
            "name_es IS NULL OR char_length(trim(name_es)) > 0",
            name="ck_uom_type_name_es_nonempty",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    name_es: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    units: Mapped[list[UomUnit]] = relationship(
        back_populates="uom_type",
        overlaps="tenant",
    )


class UomUnit(TimestampMixin, Base):
    """Tenant-owned unit code belonging to one UoM type."""

    __tablename__ = "uom_unit"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "type_id"],
            ["uom_type.tenant_id", "uom_type.id"],
        ),
        UniqueConstraint("tenant_id", "code"),
        CheckConstraint("char_length(trim(code)) > 0", name="uom_unit_code_nonempty"),
        CheckConstraint("char_length(trim(name)) > 0", name="uom_unit_name_nonempty"),
        CheckConstraint(
            "name_es IS NULL OR char_length(trim(name_es)) > 0",
            name="ck_uom_unit_name_es_nonempty",
        ),
        Index("ix_uom_unit_tenant_id_type_id", "tenant_id", "type_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    type_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    name_es: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    uom_type: Mapped[UomType] = relationship(
        back_populates="units",
        overlaps="tenant",
    )


class ProductionStage(TimestampMixin, Base):
    """Tenant-defined production stage (ceba, cria, or whatever the admin adds)."""

    __tablename__ = "production_stage"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_production_stage_tenant"),
        UniqueConstraint("tenant_id", "code", name="uq_production_stage_tenant_code"),
        CheckConstraint("char_length(trim(code)) > 0", name="ck_production_stage_code_nonempty"),
        CheckConstraint("char_length(trim(name)) > 0", name="ck_production_stage_name_nonempty"),
        CheckConstraint(
            "name_es IS NULL OR char_length(trim(name_es)) > 0",
            name="ck_production_stage_name_es_nonempty",
        ),
        CheckConstraint(
            "description IS NULL OR char_length(trim(description)) > 0",
            name="ck_production_stage_description_nonempty",
        ),
        Index("ix_production_stage_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    name_es: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    applies_to_all: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
