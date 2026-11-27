"""Reliability visibility reads for inventory counts (P1/P2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from piggies_vetpharma_track.application.ports.inventory_count import (
    BinDueForCount,
    InventoryCountWriter,
    UnadjustedVarianceException,
)
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import COUNTS_READ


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
    """Read unadjusted closed-count variances scoped to caller's ``counts.read`` sites."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        settings: TenantSettingsRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._settings = settings
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListUnadjustedVariancesCommand,
    ) -> tuple[UnadjustedVarianceException, ...]:
        """function handle."""
        policy = self._settings.get(tenant_id=context.tenant_id)
        rows = self._writer.list_unadjusted_variances(
            tenant_id=context.tenant_id,
            limit=command.limit,
            tolerance=policy.count_variance_tolerance,
        )
        return self._authorizer.filter_by_bin_sites(
            context,
            permissions=(COUNTS_READ,),
            items=rows,
            bin_ids_of=lambda row: (row.bin_id,),
        )


@dataclass(frozen=True, slots=True)
class ListBinsDueForCountResult:
    """Bins due plus the effective stale window applied."""

    items: tuple[BinDueForCount, ...]
    stale_days: int


class ListBinsDueForCountHandler:
    """Read bins due for a physical count, scoped to caller's ``counts.read`` sites."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        settings: TenantSettingsRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._writer = writer
        self._settings = settings
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListBinsDueForCountCommand,
    ) -> ListBinsDueForCountResult:
        """function handle."""
        policy = self._settings.get(tenant_id=context.tenant_id)
        stale_days = command.stale_days if command.stale_days is not None else policy.count_stale_days
        as_of = command.as_of or datetime.now(tz=UTC)
        items = self._writer.list_bins_due_for_count(
            tenant_id=context.tenant_id,
            stale_days=stale_days,
            limit=command.limit,
            as_of=as_of,
        )
        filtered = self._authorizer.filter_by_bin_sites(
            context,
            permissions=(COUNTS_READ,),
            items=items,
            bin_ids_of=lambda row: (row.bin_id,),
        )
        return ListBinsDueForCountResult(items=filtered, stale_days=stale_days)
