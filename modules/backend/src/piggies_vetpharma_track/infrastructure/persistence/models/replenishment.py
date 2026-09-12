"""Stock policies and replenishment requests (FR-7.1–FR-7.4).

``stock_policy`` stores demand / lead-time / safety-stock inputs only. The
reorder point is derived in domain code and is never a writable column.
``replenishment_request`` carries optimistic ``version`` for approvals and a
status machine draft → approved|rejected → dispatched.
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

from piggies_vetpharma_track.domain.replenishment import REQUEST_STATUSES
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Bin
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

_STATUS_CSV = ", ".join(f"'{value}'" for value in sorted(REQUEST_STATUSES))


class StockPolicy(TimestampMixin, Base):
    """Tenant-owned reorder inputs for one item at one bin."""

    __tablename__ = "stock_policy"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_stock_policy_item_tenant_id_item_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_stock_policy_bin_tenant_id_bin_id",
        ),
        CheckConstraint(
            "average_daily_demand >= 0",
            name="stock_policy_average_daily_demand_nonnegative",
        ),
        CheckConstraint(
            "lead_time_days >= 0",
            name="stock_policy_lead_time_days_nonnegative",
        ),
        CheckConstraint(
            "safety_stock >= 0",
            name="stock_policy_safety_stock_nonnegative",
        ),
        CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="stock_policy_quantity_uom_nonempty",
        ),
        UniqueConstraint(
            "tenant_id",
            "item_id",
            "bin_id",
            name="uq_stock_policy_tenant_item_bin",
        ),
        Index("ix_stock_policy_tenant_id_bin_id", "tenant_id", "bin_id"),
        Index("ix_stock_policy_tenant_id_item_id", "tenant_id", "item_id"),
        Index("ix_stock_policy_tenant_id_is_active", "tenant_id", "is_active"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    bin_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    average_daily_demand: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    lead_time_days: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    safety_stock: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    quantity_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )

    tenant: Mapped[Tenant] = relationship(back_populates="stock_policies")
    inventory_item: Mapped[InventoryItem] = relationship(
        back_populates="stock_policies",
        overlaps="stock_policies,tenant",
    )
    bin: Mapped[Bin] = relationship(
        back_populates="stock_policies",
        overlaps="stock_policies,tenant",
    )
    replenishment_requests: Mapped[list[ReplenishmentRequest]] = relationship(
        back_populates="stock_policy",
        overlaps="replenishment_requests,tenant",
    )


class ReplenishmentRequest(TimestampMixin, Base):
    """System-generated draft that requires human approval before dispatch."""

    __tablename__ = "replenishment_request"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "stock_policy_id"],
            ["stock_policy.tenant_id", "stock_policy.id"],
            name="fk_replenishment_request_policy_tenant_id_policy_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "decided_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_replenishment_request_decided_by_tenant_id_user_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "dispatched_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_replenishment_request_dispatched_by_tenant_id_user_id",
        ),
        CheckConstraint(
            f"status IN ({_STATUS_CSV})",
            name="replenishment_request_status_known",
        ),
        CheckConstraint(
            "version >= 1",
            name="replenishment_request_version_positive",
        ),
        CheckConstraint(
            "suggested_qty >= 0",
            name="replenishment_request_suggested_qty_nonnegative",
        ),
        CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="replenishment_request_quantity_uom_nonempty",
        ),
        CheckConstraint(
            "("
            "  (status = 'draft'"
            "   AND decided_at IS NULL"
            "   AND decided_by_user_id IS NULL"
            "   AND dispatched_at IS NULL"
            "   AND dispatched_by_user_id IS NULL)"
            "  OR (status = 'approved'"
            "   AND decided_at IS NOT NULL"
            "   AND decided_by_user_id IS NOT NULL"
            "   AND dispatched_at IS NULL"
            "   AND dispatched_by_user_id IS NULL)"
            "  OR (status = 'rejected'"
            "   AND decided_at IS NOT NULL"
            "   AND decided_by_user_id IS NOT NULL"
            "   AND dispatched_at IS NULL"
            "   AND dispatched_by_user_id IS NULL)"
            "  OR (status = 'dispatched'"
            "   AND decided_at IS NOT NULL"
            "   AND decided_by_user_id IS NOT NULL"
            "   AND dispatched_at IS NOT NULL"
            "   AND dispatched_by_user_id IS NOT NULL)"
            ")",
            name="replenishment_request_status_field_consistency",
        ),
        Index("ix_replenishment_request_tenant_id_status", "tenant_id", "status"),
        Index(
            "ix_replenishment_request_tenant_id_stock_policy_id",
            "tenant_id",
            "stock_policy_id",
        ),
        Index(
            "uq_replenishment_request_tenant_policy_draft",
            "tenant_id",
            "stock_policy_id",
            unique=True,
            postgresql_where=text("status = 'draft'"),
            sqlite_where=text("status = 'draft'"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    stock_policy_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    suggested_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    quantity_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    tenant: Mapped[Tenant] = relationship(
        back_populates="replenishment_requests",
        overlaps="replenishment_requests,stock_policy",
    )
    stock_policy: Mapped[StockPolicy] = relationship(
        back_populates="replenishment_requests",
        overlaps="replenishment_requests,tenant",
    )
    decided_by: Mapped[AppUser | None] = relationship(
        back_populates="decided_replenishment_requests",
        foreign_keys=[decided_by_user_id],
        overlaps="dispatched_by,dispatched_replenishment_requests",
    )
    dispatched_by: Mapped[AppUser | None] = relationship(
        back_populates="dispatched_replenishment_requests",
        foreign_keys=[dispatched_by_user_id],
        overlaps="decided_by,decided_replenishment_requests",
    )
