"""Physical inventory count aggregates (FR-6.1 / FR-6.3).

``expected_qty`` is snapshotted from the ledger at close and is never an
independently editable variance source. Variance is derived as
``counted_qty - expected_qty``.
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
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.domain.counts import COUNT_STATUSES
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Bin
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

_STATUS_CSV = ", ".join(f"'{value}'" for value in sorted(COUNT_STATUSES))


class InventoryCount(TimestampMixin, Base):
    """Tenant-owned count header with status machine open → closed."""

    __tablename__ = "inventory_count"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_inventory_count_bin_tenant_id_bin_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_inventory_count_actor_tenant_id_user_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "closed_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_inventory_count_closed_by_tenant_id_user_id",
        ),
        CheckConstraint(
            f"status IN ({_STATUS_CSV})",
            name="inventory_count_status_known",
        ),
        CheckConstraint(
            "("
            "  (status = 'open'"
            "   AND closed_at IS NULL"
            "   AND closed_by_user_id IS NULL)"
            "  OR (status = 'closed'"
            "   AND closed_at IS NOT NULL)"
            ")",
            name="inventory_count_status_close_consistency",
        ),
        Index("ix_inventory_count_tenant_id_status", "tenant_id", "status"),
        Index("ix_inventory_count_tenant_id_bin_id", "tenant_id", "bin_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    bin_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="inventory_counts")
    bin: Mapped[Bin] = relationship(back_populates="inventory_counts", overlaps="tenant")
    actor: Mapped[AppUser | None] = relationship(
        back_populates="opened_inventory_counts",
        foreign_keys=[actor_user_id],
        overlaps="closed_by,closed_inventory_counts",
    )
    closed_by: Mapped[AppUser | None] = relationship(
        back_populates="closed_inventory_counts",
        foreign_keys=[closed_by_user_id],
        overlaps="actor,opened_inventory_counts",
    )
    lines: Mapped[list[InventoryCountLine]] = relationship(
        back_populates="inventory_count",
        overlaps="inventory_count_lines,tenant",
    )


class InventoryCountLine(TimestampMixin, Base):
    """One counted item within a count; expected_qty set only at close."""

    __tablename__ = "inventory_count_line"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "count_id"],
            ["inventory_count.tenant_id", "inventory_count.id"],
            name="fk_inventory_count_line_count_tenant_id_count_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_inventory_count_line_item_tenant_id_item_id",
        ),
        CheckConstraint(
            "counted_qty >= 0",
            name="inventory_count_line_counted_qty_nonnegative",
        ),
        CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="inventory_count_line_quantity_uom_nonempty",
        ),
        CheckConstraint(
            "("
            "  (entered_qty IS NULL AND entered_uom IS NULL)"
            "  OR ("
            "    entered_qty IS NOT NULL AND entered_qty >= 0"
            "    AND entered_uom IS NOT NULL AND char_length(trim(entered_uom)) > 0"
            "  )"
            ")",
            name="entered_pair",
        ),
        UniqueConstraint(
            "tenant_id",
            "count_id",
            "item_id",
            name="uq_inventory_count_line_tenant_count_item",
        ),
        Index("ix_inventory_count_line_tenant_id_count_id", "tenant_id", "count_id"),
        Index("ix_inventory_count_line_tenant_id_item_id", "tenant_id", "item_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    count_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    counted_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    expected_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    quantity_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    entered_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    entered_uom: Mapped[str | None] = mapped_column(String(32), nullable=True)

    tenant: Mapped[Tenant] = relationship(
        back_populates="inventory_count_lines",
        overlaps="inventory_count,inventory_count_lines,lines",
    )
    inventory_count: Mapped[InventoryCount] = relationship(
        back_populates="lines",
        overlaps="inventory_count_lines,tenant",
    )
    inventory_item: Mapped[InventoryItem] = relationship(
        back_populates="inventory_count_lines",
        overlaps="inventory_count,lines,tenant",
    )
    adjustment_transactions: Mapped[list[InputTransaction]] = relationship(
        back_populates="source_count_line",
    )
