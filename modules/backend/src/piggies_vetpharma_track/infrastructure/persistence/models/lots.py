"""Tenant-owned inventory lots created at receipt (FR-3.2 / FR-4.1).

Lots are identity + provenance only — **no writable balance column**. On-hand
quantity for a lot is the sum of signed ``input_transaction`` rows.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Bin
    from piggies_vetpharma_track.infrastructure.persistence.models.platform import LotExpiryAlert
    from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
        PurchaseOrderLine,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
    from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer


class InventoryLot(TimestampMixin, Base):
    """Traceable physical batch created when goods are received into a bin."""

    __tablename__ = "inventory_lot"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_inventory_lot_item_tenant_id_item_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_inventory_lot_bin_tenant_id_bin_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_line.tenant_id", "purchase_order_line.id"],
            name="fk_inventory_lot_po_line_tenant_id_line_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "parent_lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_inventory_lot_parent_lot",
        ),
        UniqueConstraint(
            "tenant_id",
            "item_id",
            "lot_code",
            name="uq_inventory_lot_tenant_item_lot_code",
        ),
        CheckConstraint("char_length(trim(lot_code)) > 0", name="lot_code_nonempty"),
        Index("ix_inventory_lot_tenant_id_item_id", "tenant_id", "item_id"),
        Index("ix_inventory_lot_tenant_id_bin_id", "tenant_id", "bin_id"),
        Index("ix_inventory_lot_tenant_id_parent_lot_id", "tenant_id", "parent_lot_id"),
        Index(
            "ix_inventory_lot_tenant_id_expiry_date",
            "tenant_id",
            "expiry_date",
        ),
        Index(
            "ix_inventory_lot_tenant_item_bin_fefo",
            "tenant_id",
            "item_id",
            "bin_id",
            "expiry_date",
            "received_at",
            "id",
        ),
        Index(
            "ix_inventory_lot_tenant_id_purchase_order_line_id",
            "tenant_id",
            "purchase_order_line_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    bin_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    purchase_order_line_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    parent_lot_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    lot_code: Mapped[str] = mapped_column(String(64), nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="inventory_lots")
    inventory_item: Mapped[InventoryItem] = relationship(back_populates="inventory_lots")
    bin: Mapped[Bin] = relationship(back_populates="inventory_lots")
    purchase_order_line: Mapped[PurchaseOrderLine] = relationship(
        back_populates="inventory_lots",
    )
    transactions: Mapped[list[InputTransaction]] = relationship(back_populates="inventory_lot")
    stock_transfers: Mapped[list[StockTransfer]] = relationship(
        back_populates="inventory_lot",
        foreign_keys="[StockTransfer.lot_id]",
    )
    expiry_alerts: Mapped[list[LotExpiryAlert]] = relationship(back_populates="inventory_lot")
