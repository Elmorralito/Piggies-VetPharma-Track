"""SQLAlchemy adapter: VFD expiry scan with dedupe (FR-8.4)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.vfd_expiry_scanner import (
    ScanVfdsExpiringSoonRequest,
    ScanVfdsExpiringSoonResult,
    VfdExpiringSoonEvent,
)
from piggies_vetpharma_track.domain.compliance import is_vfd_expiring_soon
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import Vfd
from piggies_vetpharma_track.infrastructure.persistence.models.platform import (
    JOB_STATUS_FAILED,
    JOB_STATUS_SUCCEEDED,
    ScheduledJobRun,
    VfdExpiryAlert,
)

JOB_NAME_VFD_EXPIRY_SCAN = "vfd_expiry_scan"


class SqlAlchemyVfdExpiryScanner:
    """Emit at most one VfdExpiringSoonEvent per (tenant, vfd, within_days)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def scan(
        self,
        *,
        tenant_id: UUID,
        request: ScanVfdsExpiringSoonRequest,
    ) -> ScanVfdsExpiringSoonResult:
        """Insert new alerts plus a succeeded job run; duplicates are counted, not raised."""
        horizon = request.as_of + timedelta(days=request.within_days)
        candidates = (
            self._session.execute(
                select(Vfd)
                .where(
                    Vfd.tenant_id == tenant_id,
                    Vfd.revoked_at.is_(None),
                    Vfd.valid_to >= request.as_of,
                    Vfd.valid_to <= horizon,
                )
                .order_by(Vfd.valid_to.asc(), Vfd.id.asc())
            )
            .scalars()
            .all()
        )

        emitted: list[VfdExpiringSoonEvent] = []
        skipped = 0
        finished_at = datetime.now(tz=UTC)
        correlation_id = request.correlation_id or uuid.uuid4()

        for vfd in candidates:
            if not is_vfd_expiring_soon(
                valid_to=vfd.valid_to,
                as_of=request.as_of,
                within_days=request.within_days,
            ):
                continue
            alert_id = uuid.uuid4()
            stmt = (
                insert(VfdExpiryAlert)
                .values(
                    tenant_id=tenant_id,
                    id=alert_id,
                    vfd_id=vfd.id,
                    within_days=request.within_days,
                    valid_to=vfd.valid_to,
                    as_of_at=request.as_of,
                    correlation_id=correlation_id,
                    emitted_at=finished_at,
                )
                .on_conflict_do_nothing(
                    constraint="uq_vfd_expiry_alert_tenant_vfd_within_days",
                )
                .returning(VfdExpiryAlert.id)
            )
            inserted_id = self._session.execute(stmt).scalar_one_or_none()
            if inserted_id is None:
                skipped += 1
                continue
            emitted.append(
                VfdExpiringSoonEvent(
                    alert_id=inserted_id,
                    vfd_id=vfd.id,
                    valid_to=vfd.valid_to,
                    correlation_id=correlation_id,
                )
            )

        job_run_id = uuid.uuid4()
        self._session.add(
            ScheduledJobRun(
                tenant_id=tenant_id,
                id=job_run_id,
                job_name=JOB_NAME_VFD_EXPIRY_SCAN,
                status=JOB_STATUS_SUCCEEDED,
                started_at=request.started_at,
                finished_at=finished_at,
                alerts_emitted=len(emitted),
                alerts_skipped=skipped,
            )
        )
        self._session.flush()
        return ScanVfdsExpiringSoonResult(
            job_run_id=job_run_id,
            alerts_emitted=tuple(emitted),
            alerts_skipped_duplicate=skipped,
            status=JOB_STATUS_SUCCEEDED,
        )

    def record_failure(
        self,
        *,
        tenant_id: UUID,
        started_at: datetime,
        error_message: str,
    ) -> UUID:
        """Record a ``failed`` job run so crashes are distinguishable from no-ops."""
        finished_at = datetime.now(tz=UTC)
        job_run_id = uuid.uuid4()
        self._session.add(
            ScheduledJobRun(
                tenant_id=tenant_id,
                id=job_run_id,
                job_name=JOB_NAME_VFD_EXPIRY_SCAN,
                status=JOB_STATUS_FAILED,
                started_at=started_at,
                finished_at=finished_at,
                alerts_emitted=0,
                alerts_skipped=0,
                error_message=error_message[:2000],
            )
        )
        self._session.flush()
        return job_run_id
