"""Outbox-driven read models and projector checkpoints (NFR-6.2).

Projectors rebuild independently of ledger writes. Lag is the age of the oldest
unpublished outbox event (or zero when the backlog is empty).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant


class ProjectorCheckpoint(TimestampMixin, Base):
    """Per-tenant high-water mark for one named projector."""

    __tablename__ = "projector_checkpoint"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "projector_name", name="uq_projector_checkpoint_tenant_name"),
        CheckConstraint(
            "char_length(trim(projector_name)) > 0",
            name="projector_checkpoint_name_nonempty",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    projector_name: Mapped[str] = mapped_column(String(64), nullable=False)
    last_outbox_event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    last_event_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_projected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="projector_checkpoints")


class ReadModelStockOnHand(TimestampMixin, Base):
    """Projected stock summary rebuilt from outbox events (not authoritative).

    Live stock queries continue to SUM the ledger. This table exists so
    projectors can lag/rebuild without blocking writes (NFR-6.2).
    """

    __tablename__ = "read_model_stock_on_hand"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint(
            "tenant_id",
            "item_id",
            "bin_id",
            name="uq_read_model_stock_tenant_item_bin",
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
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    quantity_uom: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_outbox_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    projected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="read_model_stock_on_hand")
