"""Root tenant entity — top-level data-isolation boundary."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, Integer, Numeric, String, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
        InventoryItem,
        ReferenceProduct,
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
    from piggies_vetpharma_track.infrastructure.persistence.models.purchase_request import (
        PurchaseRequest,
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
    # When false, access-request create is a silent no-op (anti-enumeration).
    allow_access_requests: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    # When false, pen/bin UI is hidden and barns auto-get a default pen+bin.
    pen_bin_hierarchy_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    compliance_module_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    replenishment_module_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    transfers_module_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    ledger_module_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    feed_mill_module_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    consume_module_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    procurement_requests_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    procurement_orders_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    procurement_receive_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    # When true, consume allocates by FEFO; when false, each line must name a lot.
    fefo_consume_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    # Soft-drift band: |variance| <= tolerance skips ledger adjustment.
    count_variance_tolerance: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
        server_default=text("0"),
    )
    # When set, |variance| above this requires approved_by != actor with approver grant.
    count_approver_threshold: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6),
        nullable=True,
    )
    # Bins-due window for cycle-count prompts (days since last closed count).
    count_stale_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("7"),
    )
    # Consumption/purchase tracker rolling window (week|month, N periods, percent|stddev band).
    tracking_granularity: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        server_default=text("'month'"),
    )
    tracking_lookback_periods: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("3"),
    )
    tracking_tolerance_mode: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        server_default=text("'percent'"),
    )
    tracking_tolerance_value: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
        server_default=text("25"),
    )
    # Default UI locale for users who have not chosen a personal preference.
    default_locale: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'en_US'"),
    )
    # Canonical weight unit for new feed items and derived site/barn totals.
    feed_weight_uom: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'kg'"),
    )
    # Sliding idle timeout for owned JWTs (Redis-backed when REDIS_URL is set).
    session_idle_timeout_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=15,
        server_default=text("15"),
    )
    # Percents used when a receipt line total includes tax or a withholding.
    receipt_iva_rate_percent: Mapped[Decimal] = mapped_column(
        Numeric(8, 4),
        nullable=False,
        server_default=text("19"),
    )
    receipt_retention_rate_percent: Mapped[Decimal] = mapped_column(
        Numeric(8, 4),
        nullable=False,
        server_default=text("0"),
    )
    receipt_other_deduction_rate_percent: Mapped[Decimal] = mapped_column(
        Numeric(8, 4),
        nullable=False,
        server_default=text("0"),
    )
    # State → Calm Workshop tone for stored-receipts history rows (admin-configurable).
    receipt_status_row_tones: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    po_status_tones: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    # Field → Calm Workshop tone for correction-audit chips (admin-configurable).
    correction_audit_field_tones: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    procurement_status_highlight_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'chip'"),
    )
    # Dashboard tabs besides Summary. Summary stays available.
    dashboard_purchasing_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    dashboard_monthly_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    dashboard_stock_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    dashboard_waste_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    dashboard_balance_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    dashboard_deep_analysis_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    users: Mapped[list[AppUser]] = relationship(back_populates="tenant")
    roles: Mapped[list[Role]] = relationship(back_populates="tenant")
    sites: Mapped[list[Site]] = relationship(back_populates="tenant")
    inventory_items: Mapped[list[InventoryItem]] = relationship(back_populates="tenant")
    reference_products: Mapped[list[ReferenceProduct]] = relationship(back_populates="tenant")
    uom_conversions: Mapped[list[UomConversion]] = relationship(
        back_populates="tenant",
        overlaps="inventory_item,uom_conversions",
    )
    rations: Mapped[list[Ration]] = relationship(back_populates="tenant")
    feed_batches: Mapped[list[FeedBatch]] = relationship(back_populates="tenant")
    suppliers: Mapped[list[Supplier]] = relationship(back_populates="tenant", overlaps="suppliers")
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(back_populates="tenant")
    purchase_requests: Mapped[list[PurchaseRequest]] = relationship(back_populates="tenant")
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
