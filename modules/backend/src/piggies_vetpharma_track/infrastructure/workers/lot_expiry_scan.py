"""Worker entrypoint for near-expiry lot scans (FR-4.5)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.scan_lots_nearing_expiry import (
    ScanLotsNearingExpiryCommand,
    ScanLotsNearingExpiryHandler,
)
from piggies_vetpharma_track.domain.configuration import EffectiveSettings, effective_expiry_scan_within_days
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights_config import (
    SqlAlchemyInsightsConfigRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.lot_expiry_scanner import (
    SqlAlchemyLotExpiryScanner,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.infrastructure.workers.scan_metrics import record_scheduled_scan_metrics

# Historical scan window, kept when compliance is off so a disabled tenant does not
# pick up expiry settings it cannot edit.
FLAG_OFF_WITHIN_DAYS = 30


def resolve_lot_expiry_window(session: Session, tenant_id: UUID) -> tuple[int, bool]:
    """``(within_days, include_feed)`` for one tenant.

    Compliance off keeps the historical 30-day scan of every dated lot. Compliance on
    reads ``expiry_scan_within_days`` (or the largest bucket) and ``expiry_include_feed``.
    """
    enabled = session.execute(
        select(Tenant.compliance_module_enabled).where(Tenant.id == tenant_id)
    ).scalar_one_or_none()
    if not enabled:
        return FLAG_OFF_WITHIN_DAYS, True
    config = SqlAlchemyInsightsConfigRepository(session)
    settings = EffectiveSettings(
        config.overrides(tenant_id=tenant_id),
        tenant_values=config.tenant_values(tenant_id=tenant_id),
    )
    return effective_expiry_scan_within_days(settings), bool(settings.value("expiry_include_feed"))


@dataclass(frozen=True, slots=True)
class TenantScanOutcome:
    """class TenantScanOutcome."""

    tenant_id: UUID
    status: str
    job_run_id: UUID | None
    alerts_emitted: int
    error_message: str | None = None


def run_lot_expiry_scan_for_tenant(
    *,
    session: Session,
    tenant_id: UUID,
    as_of: date | None = None,
    within_days: int | None = None,
    include_feed: bool | None = None,
    started_at: datetime | None = None,
) -> TenantScanOutcome:
    """Run one tenant scan using the request-scoped session.

    Omit ``within_days`` and ``include_feed`` to use the tenant's compliance flag and
    expiry settings. An explicit value is for tests and one-off runs.
    """
    set_tenant_rls_context(session, tenant_id)
    if within_days is None or include_feed is None:
        resolved_days, resolved_feed = resolve_lot_expiry_window(session, tenant_id)
        if within_days is None:
            within_days = resolved_days
        if include_feed is None:
            include_feed = resolved_feed
    handler = ScanLotsNearingExpiryHandler(
        scanner=SqlAlchemyLotExpiryScanner(session),
        uow=SqlAlchemyUnitOfWork(session),
    )
    command = ScanLotsNearingExpiryCommand(
        as_of=as_of or datetime.now(tz=UTC).date(),
        within_days=within_days,
        started_at=started_at or datetime.now(tz=UTC),
        include_feed=include_feed,
    )
    try:
        result = handler.handle(tenant_id=tenant_id, command=command)
        return TenantScanOutcome(
            tenant_id=tenant_id,
            status=result.status,
            job_run_id=result.job_run_id,
            alerts_emitted=len(result.alerts_emitted),
        )
    except Exception as exc:
        return TenantScanOutcome(
            tenant_id=tenant_id,
            status="failed",
            job_run_id=None,
            alerts_emitted=0,
            error_message=str(exc),
        )


def run_lot_expiry_scan_all_tenants(
    *,
    session_factory: sessionmaker[Session],
    as_of: date | None = None,
    within_days: int | None = None,
    interval_seconds: int = 3600,
) -> list[TenantScanOutcome]:
    """Iterate active tenants and scan each in its own session/transaction.

    Records duration/failure metrics and evaluates ≥50% interval headroom (NFR-2.3).
    """
    started = time.perf_counter()
    listing = session_factory()
    try:
        tenant_ids = list(
            listing.execute(select(Tenant.id).where(Tenant.is_active.is_(True)).order_by(Tenant.id)).scalars()
        )
    finally:
        listing.close()

    outcomes: list[TenantScanOutcome] = []
    failures = 0
    for tenant_id in tenant_ids:
        session = session_factory()
        try:
            outcome = run_lot_expiry_scan_for_tenant(
                session=session,
                tenant_id=tenant_id,
                as_of=as_of,
                within_days=within_days,
            )
            outcomes.append(outcome)
            if outcome.status == "failed":
                failures += 1
        finally:
            session.close()

    record_scheduled_scan_metrics(
        job_name="lot_expiry_scan",
        duration_seconds=time.perf_counter() - started,
        interval_seconds=interval_seconds,
        failure_count=failures,
    )
    return outcomes
