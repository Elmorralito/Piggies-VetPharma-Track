"""Worker entrypoint for VFD expiry scans (FR-8.4 / NFR-2.3)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.scan_vfds_expiring_soon import (
    ScanVfdsExpiringSoonCommand,
    ScanVfdsExpiringSoonHandler,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.vfd_expiry_scanner import (
    SqlAlchemyVfdExpiryScanner,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.infrastructure.workers.scan_metrics import record_scheduled_scan_metrics


@dataclass(frozen=True, slots=True)
class TenantScanOutcome:
    """Per-tenant result of one scan pass, including failures."""

    tenant_id: UUID
    status: str
    job_run_id: UUID | None
    alerts_emitted: int
    error_message: str | None = None


def run_vfd_expiry_scan_for_tenant(
    *,
    session: Session,
    tenant_id: UUID,
    as_of: datetime | None = None,
    within_days: int = 14,
    started_at: datetime | None = None,
) -> TenantScanOutcome:
    """Run one tenant VFD expiry scan using the request-scoped session."""
    set_tenant_rls_context(session, tenant_id)
    handler = ScanVfdsExpiringSoonHandler(
        scanner=SqlAlchemyVfdExpiryScanner(session),
        uow=SqlAlchemyUnitOfWork(session),
    )
    now = datetime.now(tz=UTC)
    command = ScanVfdsExpiringSoonCommand(
        as_of=as_of or now,
        within_days=within_days,
        started_at=started_at or now,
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


def run_vfd_expiry_scan_all_tenants(
    *,
    session_factory: sessionmaker[Session],
    as_of: datetime | None = None,
    within_days: int = 14,
    interval_seconds: int = 3600,
) -> list[TenantScanOutcome]:
    """Iterate active tenants and scan each in its own session/transaction."""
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
            outcome = run_vfd_expiry_scan_for_tenant(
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
        job_name="vfd_expiry_scan",
        duration_seconds=time.perf_counter() - started,
        interval_seconds=interval_seconds,
        failure_count=failures,
    )
    return outcomes
