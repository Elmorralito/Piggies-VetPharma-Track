"""ORM: manual purchase requests (worker need → approve → PO)."""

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

from piggies_vetpharma_track.domain.purchase_request import REQUEST_STATUSES
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
        InventoryItem,
        ReferenceProduct,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
    from piggies_vetpharma_track.infrastructure.persistence.models.procurement import PurchaseOrder
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

_STATUS_CSV = ", ".join(f"'{value}'" for value in sorted(REQUEST_STATUSES))


class PurchaseRequest(TimestampMixin, Base):
    """Worker need request: no supplier/price until converted to a PO."""

    __tablename__ = "purchase_request"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "destination_site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_purchase_request_site",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "requested_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_requested_by",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "decided_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_decided_by",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "cancelled_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_cancelled_by",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "converted_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_request_converted_by",
        ),
        CheckConstraint(
            f"status IN ({_STATUS_CSV})",
            name="purchase_request_status_known",
        ),
        CheckConstraint("version >= 1", name="purchase_request_version_positive"),
        CheckConstraint(
            "note IS NULL OR char_length(trim(note)) > 0",
            name="purchase_request_note_nonempty",
        ),
        Index("ix_purchase_request_tenant_id_status", "tenant_id", "status"),
        Index(
            "ix_purchase_request_tenant_id_destination_site_id",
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
    destination_site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    note: Mapped[str | None] = mapped_column(String(512), nullable=True)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    converted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    tenant: Mapped[Tenant] = relationship(back_populates="purchase_requests")
    destination_site: Mapped[Site] = relationship(back_populates="purchase_requests")
    lines: Mapped[list[PurchaseRequestLine]] = relationship(
        back_populates="purchase_request",
        cascade="all, delete-orphan",
    )
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(
        back_populates="purchase_request",
    )
    requested_by: Mapped[AppUser] = relationship(
        foreign_keys=[requested_by_user_id],
    )


class PurchaseRequestLine(TimestampMixin, Base):
    """Unpriced need line on a purchase request."""

    __tablename__ = "purchase_request_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "purchase_request_id"],
            ["purchase_request.tenant_id", "purchase_request.id"],
            name="fk_purchase_request_line_request",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_purchase_request_line_item",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reference_product_id"],
            ["reference_product.tenant_id", "reference_product.id"],
            name="fk_purchase_request_line_product",
        ),
        UniqueConstraint(
            "tenant_id",
            "purchase_request_id",
            "line_number",
            name="uq_purchase_request_line_number",
        ),
        CheckConstraint("line_number >= 1", name="purchase_request_line_number_positive"),
        CheckConstraint("qty_requested > 0", name="purchase_request_qty_positive"),
        CheckConstraint(
            "char_length(trim(qty_uom)) > 0",
            name="purchase_request_qty_uom_nonempty",
        ),
        Index(
            "ix_purchase_request_line_request",
            "tenant_id",
            "purchase_request_id",
        ),
        Index(
            "ix_purchase_request_line_product",
            "tenant_id",
            "reference_product_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    purchase_request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    qty_requested: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    qty_uom: Mapped[str] = mapped_column(String(32), nullable=False)

    purchase_request: Mapped[PurchaseRequest] = relationship(back_populates="lines")
    reference_product: Mapped[ReferenceProduct] = relationship()
    inventory_item: Mapped[InventoryItem | None] = relationship()
