"""Tenant-owned feed rations, ingredient lines, and mill batches (FR-2.5–2.6).

``ration`` is an immutable mill recipe version (name + version). Recipe changes
create a new version row; in-place UPDATE of ration or ``ration_line`` is
rejected at the database. Lines reference ``feed_ingredient`` (canonical
catalog identity), never barn stock balances. At commit, inclusion percentages
for each version must sum to the approved total (100).

``feed_batch`` is an immutable mill production fact: ration version, mill lot
code, produced quantity, and produced_at. It is not barn inventory — no
location/bin FK and no writable balance (invariant 13). Barn stock appears
only after a later ledger receipt/transfer references the batch (FR-4.x).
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
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.domain.feed_mill import APPROVED_INCLUSION_TOTAL
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import FeedIngredient
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

_APPROVED_TOTAL = f"{APPROVED_INCLUSION_TOTAL:f}"


class Ration(TimestampMixin, Base):
    """Immutable mill recipe version within a tenant."""

    __tablename__ = "ration"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "name", "version"),
        CheckConstraint("char_length(trim(name)) > 0", name="name_nonempty"),
        CheckConstraint("char_length(trim(target_stage)) > 0", name="target_stage_nonempty"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    target_stage: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="rations")
    lines: Mapped[list[RationLine]] = relationship(
        back_populates="ration",
        cascade="all, delete-orphan",
    )
    batches: Mapped[list[FeedBatch]] = relationship(back_populates="ration")


class RationLine(TimestampMixin, Base):
    """Ingredient inclusion percentage for one immutable ration version."""

    __tablename__ = "ration_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "ration_id"],
            ["ration.tenant_id", "ration.id"],
            ondelete="CASCADE",
        ),
        # Canonical feed ingredients only — not barn stock or other item classes.
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["feed_ingredient.tenant_id", "feed_ingredient.id"],
        ),
        UniqueConstraint("tenant_id", "ration_id", "item_id"),
        CheckConstraint("pct_inclusion > 0", name="pct_inclusion_positive"),
        CheckConstraint(
            f"pct_inclusion <= {_APPROVED_TOTAL}",
            name="pct_inclusion_at_most_approved_total",
        ),
        Index("ix_ration_line_tenant_id_ration_id", "tenant_id", "ration_id"),
        Index("ix_ration_line_tenant_id_item_id", "tenant_id", "item_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    ration_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    pct_inclusion: Mapped[Decimal] = mapped_column(Numeric(9, 4), nullable=False)

    ration: Mapped[Ration] = relationship(back_populates="lines")
    feed_ingredient: Mapped[FeedIngredient] = relationship(back_populates="ration_lines")


class FeedBatch(TimestampMixin, Base):
    """Immutable mill production fact — not barn stock (invariant 13)."""

    __tablename__ = "feed_batch"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "ration_id"],
            ["ration.tenant_id", "ration.id"],
        ),
        UniqueConstraint("tenant_id", "lot_code"),
        CheckConstraint("char_length(trim(lot_code)) > 0", name="lot_code_nonempty"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("char_length(trim(quantity_uom)) > 0", name="quantity_uom_nonempty"),
        Index("ix_feed_batch_tenant_id_ration_id", "tenant_id", "ration_id"),
        Index("ix_feed_batch_tenant_id_produced_at", "tenant_id", "produced_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    ration_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lot_code: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    quantity_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    produced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="feed_batches")
    ration: Mapped[Ration] = relationship(back_populates="batches")
