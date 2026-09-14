"""Platform job and alert tables for scheduled scans (FR-4.5 / FR-8.4).

Alerts act as the deduplicated event store until the transactional outbox
(FR-9.2) lands. Job runs record scan outcomes for operability.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.compliance import Vfd
    from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

JOB_STATUS_SUCCEEDED = "succeeded"
JOB_STATUS_FAILED = "failed"
JOB_STATUSES = frozenset({JOB_STATUS_SUCCEEDED, JOB_STATUS_FAILED})


class ScheduledJobRun(TimestampMixin, Base):
    """One execution of a named scheduled job for a tenant."""

    __tablename__ = "scheduled_job_run"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        CheckConstraint(
            "status IN ('succeeded', 'failed')",
            name="scheduled_job_run_status_known",
        ),
        CheckConstraint("char_length(trim(job_name)) > 0", name="job_name_nonempty"),
        CheckConstraint("alerts_emitted >= 0", name="alerts_emitted_nonneg"),
        CheckConstraint("alerts_skipped >= 0", name="alerts_skipped_nonneg"),
        Index("ix_scheduled_job_run_tenant_id_job_name", "tenant_id", "job_name"),
        Index("ix_scheduled_job_run_tenant_id_started_at", "tenant_id", "started_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    job_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    alerts_emitted: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    alerts_skipped: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="scheduled_job_runs")


class LotExpiryAlert(TimestampMixin, Base):
    """Deduplicated near-expiry event for one lot and threshold window."""

    __tablename__ = "lot_expiry_alert"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_lot_expiry_alert_lot_tenant_id_lot_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_lot_expiry_alert_item_tenant_id_item_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_lot_expiry_alert_bin_tenant_id_bin_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "lot_id",
            "within_days",
            name="uq_lot_expiry_alert_tenant_lot_within_days",
        ),
        CheckConstraint("within_days >= 0", name="within_days_nonneg"),
        Index("ix_lot_expiry_alert_tenant_id_expiry_date", "tenant_id", "expiry_date"),
        Index("ix_lot_expiry_alert_tenant_id_emitted_at", "tenant_id", "emitted_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    lot_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    bin_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    within_days: Mapped[int] = mapped_column(Integer, nullable=False)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    emitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="lot_expiry_alerts")
    inventory_lot: Mapped[InventoryLot] = relationship(back_populates="expiry_alerts")


class VfdExpiryAlert(TimestampMixin, Base):
    """Deduplicated VfdExpiringSoonEvent (FR-8.4)."""

    __tablename__ = "vfd_expiry_alert"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "vfd_id"],
            ["vfd.tenant_id", "vfd.id"],
            name="fk_vfd_expiry_alert_vfd_tenant_id_vfd_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "vfd_id",
            "within_days",
            name="uq_vfd_expiry_alert_tenant_vfd_within_days",
        ),
        CheckConstraint("within_days >= 0", name="vfd_expiry_alert_within_days_nonneg"),
        Index("ix_vfd_expiry_alert_tenant_id_emitted_at", "tenant_id", "emitted_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    vfd_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    within_days: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    as_of_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    correlation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    emitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="vfd_expiry_alerts")
    vfd: Mapped[Vfd] = relationship(back_populates="expiry_alerts")


class DoseLimitAlert(TimestampMixin, Base):
    """Deduplicated DoseLimitApproachingEvent (FR-8.4)."""

    __tablename__ = "dose_limit_alert"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "vfd_id"],
            ["vfd.tenant_id", "vfd.id"],
            name="fk_dose_limit_alert_vfd_tenant_id_vfd_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "vfd_id",
            "threshold_ratio_bps",
            name="uq_dose_limit_alert_tenant_vfd_threshold",
        ),
        CheckConstraint(
            "threshold_ratio_bps > 0 AND threshold_ratio_bps <= 10000",
            name="dose_limit_alert_threshold_bps_range",
        ),
        CheckConstraint("consumed_dose >= 0", name="dose_limit_alert_consumed_nonneg"),
        CheckConstraint("dose_limit >= 0", name="dose_limit_alert_limit_nonneg"),
        Index("ix_dose_limit_alert_tenant_id_emitted_at", "tenant_id", "emitted_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    vfd_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    threshold_ratio_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    consumed_dose: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    dose_limit: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    correlation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    emitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="dose_limit_alerts")
    vfd: Mapped[Vfd] = relationship(back_populates="dose_limit_alerts")
