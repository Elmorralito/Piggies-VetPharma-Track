"""Outbox-driven stock read-model projector (NFR-6.2).

Advances independently of ledger writes. Lag is observable via oldest pending
outbox event age and projector checkpoint freshness.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.observability.metrics import (
    InMemoryPlatformMetrics,
    get_platform_metrics,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import (
    OUTBOX_STATUS_PENDING,
    OutboxEvent,
)
from piggies_vetpharma_track.infrastructure.persistence.models.reporting import (
    ProjectorCheckpoint,
    ReadModelStockOnHand,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context

STOCK_PROJECTOR_NAME = "stock_on_hand"


@dataclass(frozen=True, slots=True)
class ProjectorRunOutcome:
    """class ProjectorRunOutcome."""

    tenant_id: UUID
    processed: int
    lag_seconds: float


def outbox_lag_seconds(session: Session, *, tenant_id: UUID, now: datetime | None = None) -> float:
    """Age in seconds of the oldest pending outbox event (0 if none)."""
    clock = now or datetime.now(tz=UTC)
    oldest = session.execute(
        select(func.min(OutboxEvent.created_at)).where(
            OutboxEvent.tenant_id == tenant_id,
            OutboxEvent.publish_status == OUTBOX_STATUS_PENDING,
        )
    ).scalar_one_or_none()
    if oldest is None:
        return 0.0
    return max(0.0, (clock - oldest).total_seconds())


def projector_lag_seconds(
    session: Session,
    *,
    tenant_id: UUID,
    now: datetime | None = None,
) -> float:
    """Age of the oldest outbox event not yet covered by the stock projector checkpoint."""
    clock = now or datetime.now(tz=UTC)
    checkpoint = session.execute(
        select(ProjectorCheckpoint).where(
            ProjectorCheckpoint.tenant_id == tenant_id,
            ProjectorCheckpoint.projector_name == STOCK_PROJECTOR_NAME,
        )
    ).scalar_one_or_none()

    statement = select(func.min(OutboxEvent.created_at)).where(OutboxEvent.tenant_id == tenant_id)
    if checkpoint is not None and checkpoint.last_event_created_at is not None:
        last_id = checkpoint.last_outbox_event_id
        last_at = checkpoint.last_event_created_at
        if last_id is None:
            statement = statement.where(OutboxEvent.created_at > last_at)
        else:
            statement = statement.where(
                or_(
                    OutboxEvent.created_at > last_at,
                    and_(OutboxEvent.created_at == last_at, OutboxEvent.id > last_id),
                )
            )
    oldest = session.execute(statement).scalar_one_or_none()
    if oldest is None:
        return 0.0
    return max(0.0, (clock - oldest).total_seconds())


def _project_stock_from_ledger(
    session: Session,
    *,
    tenant_id: UUID,
    item_id: UUID,
    bin_id: UUID,
    source_event_id: UUID,
    projected_at: datetime,
) -> None:
    total, uom = session.execute(
        select(
            func.coalesce(func.sum(InputTransaction.quantity), 0),
            func.max(InputTransaction.quantity_uom),
        ).where(
            InputTransaction.tenant_id == tenant_id,
            InputTransaction.item_id == item_id,
            InputTransaction.bin_id == bin_id,
        )
    ).one()
    quantity = Decimal(str(total))
    stmt = pg_insert(ReadModelStockOnHand).values(
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=quantity,
        quantity_uom=uom,
        source_outbox_event_id=source_event_id,
        projected_at=projected_at,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_read_model_stock_tenant_item_bin",
        set_={
            "quantity": stmt.excluded.quantity,
            "quantity_uom": stmt.excluded.quantity_uom,
            "source_outbox_event_id": stmt.excluded.source_outbox_event_id,
            "projected_at": stmt.excluded.projected_at,
        },
    )
    session.execute(stmt)


def run_stock_projector_for_tenant(  # pylint: disable=too-many-locals
    *,
    session: Session,
    tenant_id: UUID,
    batch_size: int = 100,
    now: datetime | None = None,
    metrics: InMemoryPlatformMetrics | None = None,
) -> ProjectorRunOutcome:
    """Project outbox events that touch stock into the non-authoritative read model.

    Ledger writes are never blocked by this worker. Events without item/bin
    payload keys still advance the checkpoint so lag clears.

    Multi-replica safety (NFR-6.1): a transaction-scoped advisory lock serializes
    projectors per tenant; event claims use ``FOR UPDATE SKIP LOCKED``.
    """
    set_tenant_rls_context(session, tenant_id)
    clock = now or datetime.now(tz=UTC)
    recorder = metrics or get_platform_metrics()

    # Serialize projectors for this tenant for the duration of the transaction.
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": f"stock_projector:{tenant_id}"},
    )

    checkpoint = session.execute(
        select(ProjectorCheckpoint).where(
            ProjectorCheckpoint.tenant_id == tenant_id,
            ProjectorCheckpoint.projector_name == STOCK_PROJECTOR_NAME,
        )
    ).scalar_one_or_none()
    if checkpoint is None:
        try:
            with session.begin_nested():
                session.add(
                    ProjectorCheckpoint(
                        tenant_id=tenant_id,
                        projector_name=STOCK_PROJECTOR_NAME,
                        last_outbox_event_id=None,
                        last_event_created_at=None,
                        last_projected_at=clock,
                    )
                )
                session.flush()
        except IntegrityError:
            pass
        checkpoint = session.execute(
            select(ProjectorCheckpoint).where(
                ProjectorCheckpoint.tenant_id == tenant_id,
                ProjectorCheckpoint.projector_name == STOCK_PROJECTOR_NAME,
            )
        ).scalar_one()

    statement = select(OutboxEvent).where(OutboxEvent.tenant_id == tenant_id)
    if checkpoint.last_event_created_at is not None:
        last_id = checkpoint.last_outbox_event_id
        last_at = checkpoint.last_event_created_at
        if last_id is None:
            statement = statement.where(OutboxEvent.created_at > last_at)
        else:
            statement = statement.where(
                or_(
                    OutboxEvent.created_at > last_at,
                    and_(OutboxEvent.created_at == last_at, OutboxEvent.id > last_id),
                )
            )

    events = list(
        session.execute(
            statement.order_by(OutboxEvent.created_at.asc(), OutboxEvent.id.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        ).scalars()
    )

    processed = 0
    for event in events:
        payload = event.payload if isinstance(event.payload, dict) else {}
        item_raw = payload.get("item_id")
        bin_raw = payload.get("bin_id")
        if item_raw and bin_raw:
            _project_stock_from_ledger(
                session,
                tenant_id=tenant_id,
                item_id=UUID(str(item_raw)),
                bin_id=UUID(str(bin_raw)),
                source_event_id=event.id,
                projected_at=clock,
            )
        checkpoint.last_outbox_event_id = event.id
        checkpoint.last_event_created_at = event.created_at
        checkpoint.last_projected_at = clock
        processed += 1

    session.commit()
    lag = outbox_lag_seconds(session, tenant_id=tenant_id, now=clock)
    proj_lag = projector_lag_seconds(session, tenant_id=tenant_id, now=clock)
    recorder.set_gauge(
        name="outbox_lag_seconds",
        value=lag,
        labels={"tenant_id": str(tenant_id)},
    )
    recorder.set_gauge(
        name="projector_lag_seconds",
        value=proj_lag,
        labels={"projector": STOCK_PROJECTOR_NAME, "tenant_id": str(tenant_id)},
    )
    recorder.increment(
        name="projector_events_processed",
        amount=float(processed),
        labels={"projector": STOCK_PROJECTOR_NAME},
    )
    return ProjectorRunOutcome(tenant_id=tenant_id, processed=processed, lag_seconds=lag)


def run_stock_projector_all_tenants(
    *,
    session_factory: sessionmaker[Session],
    batch_size: int = 100,
    metrics: InMemoryPlatformMetrics | None = None,
) -> list[ProjectorRunOutcome]:
    """Run the stock projector once per active tenant."""
    listing = session_factory()
    try:
        tenant_ids = list(
            listing.execute(select(Tenant.id).where(Tenant.is_active.is_(True)).order_by(Tenant.id)).scalars()
        )
    finally:
        listing.close()

    outcomes: list[ProjectorRunOutcome] = []
    for tenant_id in tenant_ids:
        session = session_factory()
        try:
            outcomes.append(
                run_stock_projector_for_tenant(
                    session=session,
                    tenant_id=tenant_id,
                    batch_size=batch_size,
                    metrics=metrics,
                )
            )
        finally:
            session.close()
    return outcomes
