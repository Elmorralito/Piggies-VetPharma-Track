"""Reliability visibility reads for inventory counts (P1/P2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    BinDueForCount,
    InventoryCountWriter,
    UnadjustedVarianceException,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository


@dataclass(frozen=True, slots=True)
class ListUnadjustedVariancesCommand:
    """List closed count lines that still need a variance adjustment."""

    limit: int = 50


@dataclass(frozen=True, slots=True)
class ListBinsDueForCountCommand:
    """List bins whose last closed count is older than the stale window."""

    stale_days: int | None = None
    limit: int = 50
    as_of: datetime | None = None


class ListUnadjustedVariancesHandler:
    """Read unadjusted closed-count variances for manager exception queues."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        settings: TenantSettingsRepository,
    ) -> None:
        self._writer = writer
        self._settings = settings

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ListUnadjustedVariancesCommand,
    ) -> tuple[UnadjustedVarianceException, ...]:
        """function handle."""
        policy = self._settings.get(tenant_id=tenant_id)
        return self._writer.list_unadjusted_variances(
            tenant_id=tenant_id,
            limit=command.limit,
            tolerance=policy.count_variance_tolerance,
        )


@dataclass(frozen=True, slots=True)
class ListBinsDueForCountResult:
    """Bins due plus the effective stale window applied."""

    items: tuple[BinDueForCount, ...]
    stale_days: int


class ListBinsDueForCountHandler:
    """Read bins that are due for a fresh physical count (cycle prompt)."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        settings: TenantSettingsRepository,
    ) -> None:
        self._writer = writer
        self._settings = settings

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ListBinsDueForCountCommand,
    ) -> ListBinsDueForCountResult:
        """function handle."""
        policy = self._settings.get(tenant_id=tenant_id)
        stale_days = command.stale_days if command.stale_days is not None else policy.count_stale_days
        as_of = command.as_of or datetime.now(tz=UTC)
        items = self._writer.list_bins_due_for_count(
            tenant_id=tenant_id,
            stale_days=stale_days,
            limit=command.limit,
            as_of=as_of,
        )
        return ListBinsDueForCountResult(items=items, stale_days=stale_days)
