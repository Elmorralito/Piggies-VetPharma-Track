"""Transactional outbox and HTTP idempotency records (FR-9.1 / FR-9.2 / NFR-3.2)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

OUTBOX_STATUS_PENDING = "pending"
OUTBOX_STATUS_PUBLISHED = "published"
OUTBOX_STATUSES = frozenset({OUTBOX_STATUS_PENDING, OUTBOX_STATUS_PUBLISHED})


class OutboxEvent(TimestampMixin, Base):
    """Domain event persisted in the same transaction as the state change."""

    __tablename__ = "outbox_event"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        CheckConstraint(
            "publish_status IN ('pending', 'published')",
            name="outbox_event_publish_status_known",
        ),
        CheckConstraint("char_length(trim(event_type)) > 0", name="outbox_event_type_nonempty"),
        CheckConstraint(
            "char_length(trim(aggregate_type)) > 0",
            name="outbox_event_aggregate_type_nonempty",
        ),
        CheckConstraint("attempt_count >= 0", name="outbox_event_attempt_count_nonneg"),
        UniqueConstraint("tenant_id", "id", name="uq_outbox_event_tenant_id"),
        Index("ix_outbox_event_tenant_id_publish_status", "tenant_id", "publish_status"),
        Index(
            "ix_outbox_event_pending_claim",
            "tenant_id",
            "created_at",
            "id",
            postgresql_where=text("publish_status = 'pending'"),
            sqlite_where=text("publish_status = 'pending'"),
        ),
        Index("ix_outbox_event_tenant_id_aggregate", "tenant_id", "aggregate_type", "aggregate_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    publish_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'pending'"),
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="outbox_events")


class IdempotencyRecord(TimestampMixin, Base):
    """Stored HTTP response for a tenant-scoped Idempotency-Key."""

    __tablename__ = "idempotency_record"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        CheckConstraint(
            "char_length(trim(idempotency_key)) > 0",
            name="idempotency_record_key_nonempty",
        ),
        CheckConstraint(
            "char_length(trim(request_path)) > 0",
            name="idempotency_record_path_nonempty",
        ),
        CheckConstraint(
            "char_length(payload_hash) = 64",
            name="idempotency_record_payload_hash_sha256",
        ),
        CheckConstraint(
            "response_status BETWEEN 100 AND 599",
            name="idempotency_record_status_http",
        ),
        UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_idempotency_record_tenant_key",
        ),
        Index("ix_idempotency_record_tenant_id_key", "tenant_id", "idempotency_key"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    request_method: Mapped[str] = mapped_column(String(16), nullable=False)
    request_path: Mapped[str] = mapped_column(String(512), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="idempotency_records")
