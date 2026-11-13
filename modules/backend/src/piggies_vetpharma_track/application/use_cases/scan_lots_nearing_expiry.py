"""Scan lots nearing expiry and emit deduplicated alerts (FR-4.5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.lot_expiry_scanner import (
    LotExpiryScanner,
    ScanLotsNearingExpiryRequest,
    ScanLotsNearingExpiryResult,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class ScanLotsNearingExpiryCommand:
    """class ScanLotsNearingExpiryCommand."""

    as_of: date
    within_days: int
    started_at: datetime
    include_feed: bool = True


class ScanLotsNearingExpiryHandler:
    """Orchestrate FR-4.5 expiry scan inside one Unit of Work.

    On failure, rolls back alert writes then commits a ``failed`` job-run row
    so operators can distinguish crashes from never-started scans.
    """

    def __init__(
        self,
        *,
        scanner: LotExpiryScanner,
        uow: UnitOfWork,
    ) -> None:
        self._scanner = scanner
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ScanLotsNearingExpiryCommand,
    ) -> ScanLotsNearingExpiryResult:
        """function handle."""
        if command.within_days < 0:
            raise ValueError("within_days must be >= 0")

        try:
            result = self._scanner.scan(
                tenant_id=tenant_id,
                request=ScanLotsNearingExpiryRequest(
                    as_of=command.as_of,
                    within_days=command.within_days,
                    started_at=command.started_at,
                    include_feed=command.include_feed,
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
