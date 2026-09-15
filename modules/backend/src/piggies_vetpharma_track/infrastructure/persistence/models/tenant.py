"""Root tenant entity — top-level data-isolation boundary."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
        InventoryItem,
        UomConversion,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.compliance import (
        AnimalGroup,
        Vfd,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.counts import (
        InventoryCount,
        InventoryCountLine,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.feed_mill import FeedBatch, Ration
    from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, Role
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
    from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
    from piggies_vetpharma_track.infrastructure.persistence.models.platform import (
        DoseLimitAlert,
        LotExpiryAlert,
        ScheduledJobRun,
        VfdExpiryAlert,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
        PurchaseOrder,
        Supplier,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.reliability import (
        IdempotencyRecord,
        OutboxEvent,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
        ReplenishmentRequest,
        StockPolicy,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.reporting import (
        ProjectorCheckpoint,
        ReadModelStockOnHand,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer


class Tenant(TimestampMixin, Base):
    """Organization that owns all downstream tenant-scoped rows."""

    __tablename__ = "tenant"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    users: Mapped[list[AppUser]] = relationship(back_populates="tenant")
    roles: Mapped[list[Role]] = relationship(back_populates="tenant")
    sites: Mapped[list[Site]] = relationship(back_populates="tenant")
    inventory_items: Mapped[list[InventoryItem]] = relationship(back_populates="tenant")
    uom_conversions: Mapped[list[UomConversion]] = relationship(
        back_populates="tenant",
        overlaps="inventory_item,uom_conversions",
    )
    rations: Mapped[list[Ration]] = relationship(back_populates="tenant")
    feed_batches: Mapped[list[FeedBatch]] = relationship(back_populates="tenant")
    suppliers: Mapped[list[Supplier]] = relationship(back_populates="tenant")
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(back_populates="tenant")
    inventory_lots: Mapped[list[InventoryLot]] = relationship(back_populates="tenant")
    input_transactions: Mapped[list[InputTransaction]] = relationship(back_populates="tenant")
    stock_transfers: Mapped[list[StockTransfer]] = relationship(back_populates="tenant")
    inventory_counts: Mapped[list[InventoryCount]] = relationship(back_populates="tenant")
    inventory_count_lines: Mapped[list[InventoryCountLine]] = relationship(back_populates="tenant")
    stock_policies: Mapped[list[StockPolicy]] = relationship(back_populates="tenant")
    replenishment_requests: Mapped[list[ReplenishmentRequest]] = relationship(
        back_populates="tenant",
    )
    scheduled_job_runs: Mapped[list[ScheduledJobRun]] = relationship(back_populates="tenant")
    lot_expiry_alerts: Mapped[list[LotExpiryAlert]] = relationship(back_populates="tenant")
    animal_groups: Mapped[list[AnimalGroup]] = relationship(back_populates="tenant")
    vfds: Mapped[list[Vfd]] = relationship(back_populates="tenant")
    vfd_expiry_alerts: Mapped[list[VfdExpiryAlert]] = relationship(back_populates="tenant")
    dose_limit_alerts: Mapped[list[DoseLimitAlert]] = relationship(back_populates="tenant")
    outbox_events: Mapped[list[OutboxEvent]] = relationship(back_populates="tenant")
    idempotency_records: Mapped[list[IdempotencyRecord]] = relationship(back_populates="tenant")
    projector_checkpoints: Mapped[list[ProjectorCheckpoint]] = relationship(
        back_populates="tenant",
    )
    read_model_stock_on_hand: Mapped[list[ReadModelStockOnHand]] = relationship(
        back_populates="tenant",
    )
