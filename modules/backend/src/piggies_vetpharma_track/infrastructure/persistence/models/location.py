"""Tenant-owned site → barn → pen → bin hierarchy (FR-1.3).

Parent/child edges use composite FKs that include tenant_id so a child cannot
reference a parent owned by another tenant. Capacity metadata lives on bin;
quantity and UoM are both null or both set, with a positive quantity when set.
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
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.compliance import AnimalGroup
    from piggies_vetpharma_track.infrastructure.persistence.models.counts import InventoryCount
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
    from piggies_vetpharma_track.infrastructure.persistence.models.procurement import PurchaseOrder
    from piggies_vetpharma_track.infrastructure.persistence.models.purchase_request import (
        PurchaseRequest,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import StockPolicy
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant


class Site(TimestampMixin, Base):
    """Top-level physical site within a tenant."""

    __tablename__ = "site"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_site_created_by",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "production_stage_id"],
            ["production_stage.tenant_id", "production_stage.id"],
            name="fk_site_production_stage",
        ),
        UniqueConstraint("tenant_id", "code"),
        CheckConstraint("char_length(trim(timezone)) > 0", name="site_timezone_nonempty"),
        CheckConstraint(
            "country_code IS NULL OR (char_length(country_code) = 2 AND country_code = upper(country_code))",
            name="country_code_iso3166",
        ),
        CheckConstraint(
            "feed_storage_mode IN ('sacks', 'hoppers', 'both')",
            name="feed_storage_mode_known",
        ),
        Index("ix_site_tenant_id_created_by_user_id", "tenant_id", "created_by_user_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default=text("'UTC'"))
    country_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    feed_storage_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'both'"),
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    production_stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="sites")
    barns: Mapped[list[Barn]] = relationship(back_populates="site")
    animal_groups: Mapped[list[AnimalGroup]] = relationship(back_populates="site")
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(back_populates="destination_site")
    purchase_requests: Mapped[list[PurchaseRequest]] = relationship(
        back_populates="destination_site",
    )


class Barn(TimestampMixin, Base):
    """Building under a site."""

    __tablename__ = "barn"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "site_id"],
            ["site.tenant_id", "site.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_barn_created_by",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "production_stage_id"],
            ["production_stage.tenant_id", "production_stage.id"],
            name="fk_barn_production_stage",
        ),
        UniqueConstraint("tenant_id", "site_id", "code"),
        CheckConstraint(
            "feed_storage_mode IS NULL OR feed_storage_mode IN ('sacks', 'hoppers', 'both')",
            name="feed_storage_mode_known",
        ),
        Index("ix_barn_tenant_id_site_id", "tenant_id", "site_id"),
        Index("ix_barn_tenant_id_created_by_user_id", "tenant_id", "created_by_user_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    feed_storage_mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    production_stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    site: Mapped[Site] = relationship(back_populates="barns")
    pens: Mapped[list[Pen]] = relationship(back_populates="barn")


class Pen(TimestampMixin, Base):
    """Animal-group area under a barn."""

    __tablename__ = "pen"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "barn_id"],
            ["barn.tenant_id", "barn.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_pen_created_by",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "production_stage_id"],
            ["production_stage.tenant_id", "production_stage.id"],
            name="fk_pen_production_stage",
        ),
        UniqueConstraint("tenant_id", "barn_id", "code"),
        Index("ix_pen_tenant_id_barn_id", "tenant_id", "barn_id"),
        Index("ix_pen_tenant_id_created_by_user_id", "tenant_id", "created_by_user_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    barn_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    production_stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    barn: Mapped[Barn] = relationship(back_populates="pens")
    bins: Mapped[list[Bin]] = relationship(back_populates="pen")


class Bin(TimestampMixin, Base):
    """Storage bin under a pen; optional capacity quantity + UoM."""

    __tablename__ = "bin"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "pen_id"],
            ["pen.tenant_id", "pen.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_bin_created_by",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "production_stage_id"],
            ["production_stage.tenant_id", "production_stage.id"],
            name="fk_bin_production_stage",
        ),
        UniqueConstraint("tenant_id", "pen_id", "code"),
        Index("ix_bin_tenant_id_pen_id", "tenant_id", "pen_id"),
        Index("ix_bin_tenant_id_created_by_user_id", "tenant_id", "created_by_user_id"),
        CheckConstraint(
            "("
            "  (capacity_quantity IS NULL AND capacity_uom IS NULL)"
            "  OR (capacity_quantity IS NOT NULL AND capacity_uom IS NOT NULL"
            "      AND capacity_quantity > 0)"
            ")",
            name="capacity_pair",
        ),
        CheckConstraint(
            "storage_kind IN ('general', 'sack_storage', 'hopper')",
            name="storage_kind_known",
        ),
        CheckConstraint(
            "storage_kind <> 'hopper' OR (capacity_quantity IS NOT NULL AND capacity_uom IS NOT NULL)",
            name="hopper_requires_capacity",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    pen_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_kind: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'general'"),
    )
    capacity_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    capacity_uom: Mapped[str | None] = mapped_column(String(32), nullable=True)
    production_stage_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    pen: Mapped[Pen] = relationship(back_populates="bins")
    inventory_lots: Mapped[list[InventoryLot]] = relationship(back_populates="bin")
    input_transactions: Mapped[list[InputTransaction]] = relationship(back_populates="bin")
    inventory_counts: Mapped[list[InventoryCount]] = relationship(back_populates="bin")
    stock_policies: Mapped[list[StockPolicy]] = relationship(back_populates="bin")
