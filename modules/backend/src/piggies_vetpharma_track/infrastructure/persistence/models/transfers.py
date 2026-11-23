"""Paired stock-transfer aggregate (FR-5.1).

A completed transfer references exactly two ledger legs (``transfer_out`` +
``transfer_in``). Initiated and cancelled transfers have no legs.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.domain.transfers import TRANSFER_STATUSES
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
    from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

_STATUS_CSV = ", ".join(f"'{value}'" for value in sorted(TRANSFER_STATUSES))


class StockTransfer(TimestampMixin, Base):
    """Tenant-owned transfer header with status machine initiated → completed|cancelled."""

    __tablename__ = "stock_transfer"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_stock_transfer_item_tenant_id_item_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_stock_transfer_lot_tenant_id_lot_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_stock_transfer_dest_lot_tenant_id_lot_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_stock_transfer_source_bin_tenant_id_bin_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_stock_transfer_dest_bin_tenant_id_bin_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "outbound_transaction_id"],
            ["input_transaction.tenant_id", "input_transaction.id"],
            name="fk_stock_transfer_outbound_tenant_id_txn_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "inbound_transaction_id"],
            ["input_transaction.tenant_id", "input_transaction.id"],
            name="fk_stock_transfer_inbound_tenant_id_txn_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_stock_transfer_actor_tenant_id_user_id",
        ),
        CheckConstraint(
            f"status IN ({_STATUS_CSV})",
            name="stock_transfer_status_known",
        ),
        CheckConstraint("quantity > 0", name="stock_transfer_quantity_positive"),
        CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="stock_transfer_quantity_uom_nonempty",
        ),
        CheckConstraint(
            "source_bin_id <> destination_bin_id",
            name="stock_transfer_bins_distinct",
        ),
        CheckConstraint(
            "("
            "  (entered_quantity IS NULL AND entered_uom IS NULL AND conversion_factor IS NULL)"
            "  OR ("
            "    entered_quantity IS NOT NULL AND entered_quantity > 0"
            "    AND entered_uom IS NOT NULL AND char_length(trim(entered_uom)) > 0"
            "    AND conversion_factor IS NOT NULL AND conversion_factor > 0"
            "  )"
            ")",
            name="stock_transfer_conversion_triplet",
        ),
        CheckConstraint(
            "("
            "  (status = 'initiated'"
            "   AND outbound_transaction_id IS NULL"
            "   AND inbound_transaction_id IS NULL"
            "   AND completed_at IS NULL"
            "   AND cancelled_at IS NULL)"
            "  OR (status = 'cancelled'"
            "   AND outbound_transaction_id IS NULL"
            "   AND inbound_transaction_id IS NULL"
            "   AND cancelled_at IS NOT NULL"
            "   AND completed_at IS NULL)"
            "  OR (status = 'completed'"
            "   AND outbound_transaction_id IS NOT NULL"
            "   AND inbound_transaction_id IS NOT NULL"
            "   AND outbound_transaction_id <> inbound_transaction_id"
            "   AND completed_at IS NOT NULL"
            "   AND cancelled_at IS NULL)"
            ")",
            name="stock_transfer_status_leg_consistency",
        ),
        Index("ix_stock_transfer_tenant_id_status", "tenant_id", "status"),
        Index("ix_stock_transfer_tenant_id_lot_id", "tenant_id", "lot_id"),
        Index(
            "uq_stock_transfer_tenant_lot_initiated",
            "tenant_id",
            "lot_id",
            unique=True,
            postgresql_where=text("status = 'initiated'"),
            sqlite_where=text("status = 'initiated'"),
        ),
        Index(
            "ix_stock_transfer_tenant_id_source_bin_id",
            "tenant_id",
            "source_bin_id",
        ),
        Index(
            "ix_stock_transfer_tenant_id_destination_bin_id",
            "tenant_id",
            "destination_bin_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lot_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_bin_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_bin_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    quantity_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    destination_lot_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    entered_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    entered_uom: Mapped[str | None] = mapped_column(String(32), nullable=True)
    conversion_factor: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    outbound_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    inbound_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    initiated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="stock_transfers")
    inventory_item: Mapped[InventoryItem] = relationship(back_populates="stock_transfers")
    inventory_lot: Mapped[InventoryLot] = relationship(
        back_populates="stock_transfers",
        foreign_keys="[StockTransfer.lot_id]",
    )
    actor: Mapped[AppUser | None] = relationship(back_populates="stock_transfers")


class StockTransferMetadataCorrection(Base):
    """Append-only audit of initiated-transfer header fixes from the corrections module."""

    __tablename__ = "stock_transfer_metadata_correction"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "stock_transfer_id"],
            ["stock_transfer.tenant_id", "stock_transfer.id"],
            name="fk_stock_transfer_metadata_correction_xfer",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_stock_transfer_metadata_correction_actor",
        ),
        CheckConstraint(
            "char_length(trim(reason)) >= 3",
            name="stock_transfer_metadata_correction_reason_len",
        ),
        Index(
            "ix_stock_transfer_metadata_correction_tenant_xfer",
            "tenant_id",
            "stock_transfer_id",
            "created_at",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    stock_transfer_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    fields_changed: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    before_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    after_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )
