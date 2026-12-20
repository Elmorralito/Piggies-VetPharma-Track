"""Postgres-polling outbox relay (FR-9.2 / NFR-3.2).

At-least-once delivery: unpublished rows are retried and attempt counts are
recorded. ``publish_status`` becomes ``published`` only after confirmed delivery.
Consumers dedupe on stable ``outbox_event.id``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.observability.metric_names import (
    METRIC_OUTBOX_DELIVERY_FAILED,
)
from piggies_vetpharma_track.infrastructure.observability.metrics import get_platform_metrics
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import (
    OUTBOX_STATUS_PENDING,
    OUTBOX_STATUS_PUBLISHED,
    OutboxEvent,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context

# Delivery sink: return True on confirmed delivery, False/raise on failure.
OutboxSink = Callable[[OutboxEvent], bool]


def log_outbox_sink(event: OutboxEvent) -> bool:
    """V1 sink: acknowledge delivery without an external broker."""
    _ = event
    return True


@dataclass(frozen=True, slots=True)
class OutboxRelayOutcome:
    """class OutboxRelayOutcome."""

    tenant_id: UUID
    claimed: int
    published: int
    failed: int


def _claim_pending(
    session: Session,
    *,
    tenant_id: UUID,
    limit: int,
) -> list[OutboxEvent]:
    rows = list(
        session.execute(
            select(OutboxEvent)
            .where(
                OutboxEvent.tenant_id == tenant_id,
                OutboxEvent.publish_status == OUTBOX_STATUS_PENDING,
            )
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).scalars()
    )
    return rows


def run_outbox_relay_for_tenant(
    *,
    session: Session,
    tenant_id: UUID,
    sink: OutboxSink = log_outbox_sink,
    batch_size: int = 100,
    now: datetime | None = None,
) -> OutboxRelayOutcome:
    """Claim pending outbox rows for one tenant and attempt delivery."""
    set_tenant_rls_context(session, tenant_id)
    clock = now or datetime.now(tz=UTC)
    claimed = _claim_pending(session, tenant_id=tenant_id, limit=batch_size)
    published = 0
    failed = 0
    for event in claimed:
        event.attempt_count += 1
        event.last_attempt_at = clock
        try:
            ok = sink(event)
            if not ok:
                event.last_error = "sink returned false"
                failed += 1
                get_platform_metrics().increment(name=METRIC_OUTBOX_DELIVERY_FAILED)
                continue
            event.publish_status = OUTBOX_STATUS_PUBLISHED
            event.published_at = clock
            event.last_error = None
            published += 1
        except Exception as exc:  # noqa: BLE001 — relay must not crash the batch
            event.last_error = str(exc)[:2000]
            failed += 1
            get_platform_metrics().increment(name=METRIC_OUTBOX_DELIVERY_FAILED)
    session.commit()
    return OutboxRelayOutcome(
        tenant_id=tenant_id,
        claimed=len(claimed),
        published=published,
        failed=failed,
    )


def run_outbox_relay_all_tenants(
    *,
    session_factory: sessionmaker[Session],
    sink: OutboxSink = log_outbox_sink,
    batch_size: int = 100,
) -> list[OutboxRelayOutcome]:
    """Poll every active tenant for unpublished outbox rows."""
    listing = session_factory()
    try:
        tenant_ids = list(
            listing.execute(select(Tenant.id).where(Tenant.is_active.is_(True)).order_by(Tenant.id)).scalars()
        )
    finally:
        listing.close()

    outcomes: list[OutboxRelayOutcome] = []
    for tenant_id in tenant_ids:
        session = session_factory()
        try:
            outcomes.append(
                run_outbox_relay_for_tenant(
                    session=session,
                    tenant_id=tenant_id,
                    sink=sink,
                    batch_size=batch_size,
                )
            )
        finally:
            session.close()
    return outcomes


logger = logging.getLogger(__name__)


class MultiTenantOutboxRelay:
    """``papita.jobs.RelayLike`` facade over ``run_outbox_relay_all_tenants``."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        sink: OutboxSink = log_outbox_sink,
        batch_size: int = 100,
    ) -> None:
        self._session_factory = session_factory
        self._sink = sink
        self.batch_size = batch_size

    def relay_once(self) -> int:
        """Drain one batch per active tenant; return published count to avoid retry storms."""
        outcomes = run_outbox_relay_all_tenants(
            session_factory=self._session_factory,
            sink=self._sink,
            batch_size=self.batch_size,
        )
        claimed = sum(o.claimed for o in outcomes)
        published = sum(o.published for o in outcomes)
        failed = sum(o.failed for o in outcomes)
        if claimed or failed:
            logger.info(
                "outbox relay claimed=%s published=%s failed=%s tenants=%s",
                claimed,
                published,
                failed,
                len(outcomes),
            )
        return published


def outbox_event_as_dict(event: OutboxEvent) -> dict[str, Any]:
    """Stable consumer payload including the dedupe id."""
    return {
        "event_id": str(event.id),
        "tenant_id": str(event.tenant_id),
        "event_type": event.event_type,
        "aggregate_type": event.aggregate_type,
        "aggregate_id": str(event.aggregate_id),
        "correlation_id": str(event.correlation_id) if event.correlation_id else None,
        "idempotency_key": event.idempotency_key,
        "payload": event.payload,
    }
