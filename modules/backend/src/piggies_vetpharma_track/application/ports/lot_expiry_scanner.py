"""Port for near-expiry lot scanning (FR-4.5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ScanLotsNearingExpiryRequest:
    """Scan parameters for one tenant run."""

    as_of: date
    within_days: int
    started_at: datetime
    include_feed: bool = True


@dataclass(frozen=True, slots=True)
class LotExpiryAlertEvent:
    """One deduplicated near-expiry alert emitted for a lot."""

    lot_id: UUID
    item_id: UUID
    bin_id: UUID
    expiry_date: date
    alert_id: UUID


@dataclass(frozen=True, slots=True)
class ScanLotsNearingExpiryResult:
    """Outcome of one scheduled scan."""

    job_run_id: UUID
    alerts_emitted: tuple[LotExpiryAlertEvent, ...]
    alerts_skipped_duplicate: int
    status: str


class LotExpiryScanner(Protocol):
    """Resumable scan that emits at most one alert per lot/threshold."""

    def scan(
        self,
        *,
        tenant_id: UUID,
        request: ScanLotsNearingExpiryRequest,
    ) -> ScanLotsNearingExpiryResult:
        """Insert job outcome + new alerts; caller commits the Unit of Work."""

    def record_failure(
        self,
        *,
        tenant_id: UUID,
        started_at: datetime,
        error_message: str,
    ) -> UUID:
        """Record a failed job run after the scan Unit of Work rolled back."""
