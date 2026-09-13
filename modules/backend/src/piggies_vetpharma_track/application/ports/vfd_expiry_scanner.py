"""Port for VFD expiry scans (FR-8.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ScanVfdsExpiringSoonRequest:
    """Scan parameters for one tenant run."""

    as_of: datetime
    within_days: int
    started_at: datetime
    correlation_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class VfdExpiringSoonEvent:
    """One deduplicated expiry alert emitted for a VFD version."""

    alert_id: UUID
    vfd_id: UUID
    valid_to: datetime
    correlation_id: UUID


@dataclass(frozen=True, slots=True)
class ScanVfdsExpiringSoonResult:
    """Outcome of one scheduled scan."""

    job_run_id: UUID
    alerts_emitted: tuple[VfdExpiringSoonEvent, ...]
    alerts_skipped_duplicate: int
    status: str


class VfdExpiryScanner(Protocol):
    """Scan that emits at most one alert per VFD/threshold."""

    def scan(
        self,
        *,
        tenant_id: UUID,
        request: ScanVfdsExpiringSoonRequest,
    ) -> ScanVfdsExpiringSoonResult:
        """Insert job outcome + new alerts; caller commits the Unit of Work."""

    def record_failure(
        self,
        *,
        tenant_id: UUID,
        started_at: datetime,
        error_message: str,
    ) -> UUID:
        """Record a failed job run after the scan Unit of Work rolled back."""
