"""Tenant-owned suppliers, purchase orders, and priced lines (FR-3.1).

Procurement starts lot traceability: a purchase order belongs to a supplier and
a destination site, and carries priced item lines. Header status is **not** a
writable column — it is derived from ``confirmed_at`` and later receipt facts
(FR-3.3). Line cancellation is an explicit ``cancelled_at`` fact.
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
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant


class Supplier(TimestampMixin, Base):
    """External supply party within a tenant."""

    __tablename__ = "supplier"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "code"),
        CheckConstraint("char_length(trim(code)) > 0", name="code_nonempty"),
        CheckConstraint("char_length(trim(name)) > 0", name="name_nonempty"),
        Index(
            "ix_supplier_tenant_id_active",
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
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    tenant: Mapped[Tenant] = relationship(back_populates="suppliers")
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(back_populates="supplier")


class PurchaseOrder(TimestampMixin, Base):
    """Supplier purchase order destined for a site (no stored header status)."""

    __tablename__ = "purchase_order"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_site_id"],
            ["site.tenant_id", "site.id"],
        ),
        UniqueConstraint("tenant_id", "po_number"),
        CheckConstraint("char_length(trim(po_number)) > 0", name="po_number_nonempty"),
        Index("ix_purchase_order_tenant_id_supplier_id", "tenant_id", "supplier_id"),
        Index(
            "ix_purchase_order_tenant_id_destination_site_id",
            "tenant_id",
            "destination_site_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    po_number: Mapped[str] = mapped_column(String(64), nullable=False)
    # Lifecycle fact only — receiving statuses are derived from receipt rows (FR-3.3).
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="purchase_orders")
    supplier: Mapped[Supplier] = relationship(back_populates="purchase_orders")
    destination_site: Mapped[Site] = relationship(back_populates="purchase_orders")
    lines: Mapped[list[PurchaseOrderLine]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
    )


class PurchaseOrderLine(TimestampMixin, Base):
    """Priced item line on a purchase order; supports explicit cancellation."""

    __tablename__ = "purchase_order_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_order.tenant_id", "purchase_order.id"],
            name="fk_po_line_po_tenant_id_po_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_po_line_item_tenant_id_item_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "purchase_order_id",
            "line_number",
            name="uq_po_line_tenant_po_line_number",
        ),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint("qty_ordered > 0", name="qty_ordered_positive"),
        CheckConstraint("char_length(trim(qty_uom)) > 0", name="qty_uom_nonempty"),
        CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),
        CheckConstraint(
            "char_length(currency) = 3 AND currency = upper(currency)",
            name="currency_iso4217",
        ),
        Index(
            "ix_po_line_tenant_id_purchase_order_id",
            "tenant_id",
            "purchase_order_id",
        ),
        Index("ix_po_line_tenant_id_item_id", "tenant_id", "item_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    qty_ordered: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    qty_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="lines")
    inventory_item: Mapped[InventoryItem] = relationship(back_populates="purchase_order_lines")
