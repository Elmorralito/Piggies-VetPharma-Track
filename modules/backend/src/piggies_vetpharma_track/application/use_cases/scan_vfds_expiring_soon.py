"""Scan VFDs nearing expiry and emit deduplicated alerts (FR-8.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.ports.vfd_expiry_scanner import (
    ScanVfdsExpiringSoonRequest,
    ScanVfdsExpiringSoonResult,
    VfdExpiryScanner,
)


@dataclass(frozen=True, slots=True)
class ScanVfdsExpiringSoonCommand:
    """Application command: scan one tenant for VFDs expiring within a horizon."""

    as_of: datetime
    within_days: int
    started_at: datetime
    correlation_id: UUID | None = None


class ScanVfdsExpiringSoonHandler:
    """Orchestrate FR-8.4 VFD expiry scan inside one Unit of Work."""

    def __init__(
        self,
        *,
        scanner: VfdExpiryScanner,
        uow: UnitOfWork,
    ) -> None:
        self._scanner = scanner
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ScanVfdsExpiringSoonCommand,
    ) -> ScanVfdsExpiringSoonResult:
        """Commit alerts on success; commit a ``failed`` job run on error, then re-raise."""
        if command.within_days < 0:
            raise ValueError("within_days must be >= 0")

        try:
            result = self._scanner.scan(
                tenant_id=tenant_id,
                request=ScanVfdsExpiringSoonRequest(
                    as_of=command.as_of,
                    within_days=command.within_days,
                    started_at=command.started_at,
                    correlation_id=command.correlation_id,
                ),
            )
            self._uow.commit()
        except Exception as exc:
            self._uow.rollback()
            self._scanner.record_failure(
                tenant_id=tenant_id,
                started_at=command.started_at,
                error_message=str(exc),
            )
            self._uow.commit_durable()
            raise
        return result
