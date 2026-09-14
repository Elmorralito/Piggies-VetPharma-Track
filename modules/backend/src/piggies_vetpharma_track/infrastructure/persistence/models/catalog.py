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
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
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
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import StockPolicy
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
    from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer

_ITEM_CLASS_CHECK = (
    f"item_class IN ('{ITEM_CLASS_FEED_INGREDIENT}', '{ITEM_CLASS_MEDICAL_PRODUCT}', '{ITEM_CLASS_SUPPLY}')"
)
_STORAGE_CONDITION_CHECK = (
    "storage_condition IN (" + ", ".join(f"'{value}'" for value in sorted(STORAGE_CONDITIONS)) + ")"
)


class InventoryItem(TimestampMixin, Base):
    """Canonical product master within a tenant."""

    __tablename__ = "inventory_item"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "code"),
        # Enables subtype FKs that pin (tenant_id, id, item_class) together.
        UniqueConstraint("tenant_id", "id", "item_class"),
        CheckConstraint(_ITEM_CLASS_CHECK, name="item_class_allowed"),
        CheckConstraint("char_length(trim(base_uom)) > 0", name="base_uom_nonempty"),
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

    tenant: Mapped[Tenant] = relationship(back_populates="inventory_items")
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
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    item_class: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text(f"'{ITEM_CLASS_FEED_INGREDIENT}'"),
    )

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
