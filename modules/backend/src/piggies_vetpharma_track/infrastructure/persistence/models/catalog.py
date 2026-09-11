"""Tenant-owned inventory items and 1:1 subtype extensions (FR-2.1, FR-2.2).

``inventory_item`` is the canonical product master. ``feed_ingredient`` and
``medical_product`` share the item primary key and pin ``item_class`` through a
composite FK so a subtype cannot attach to the wrong class. Feed/medical masters
require their subtype row at commit (deferred constraint triggers). Class
mutation is blocked at the database; reclassification is deactivate+create, not
an in-place update.

``medical_product`` stores regulated attributes used by VFD gating and
withdrawal derivation (FR-2.2). Per the source ERD: ``storage_condition`` is a
closed enum; ``controlled_schedule`` is nullable free text.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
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
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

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
