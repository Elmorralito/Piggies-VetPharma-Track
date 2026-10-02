"""Minimum tenant setup: known roles + standard UoM catalog."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.tenant_bootstrap import (
    TenantBootstrapRepository,
    TenantBootstrapResult,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class EnsureTenantMinimumSetupCommand:
    """Run idempotent minimum bootstrap for an existing tenant."""

    tenant_id: UUID


class EnsureTenantMinimumSetupHandler:
    """Ensure roles + UoM defaults exist for a tenant (safe to re-run)."""

    def __init__(self, *, bootstrap: TenantBootstrapRepository, uow: UnitOfWork) -> None:
        self._bootstrap = bootstrap
        self._uow = uow

    def handle(self, command: EnsureTenantMinimumSetupCommand) -> TenantBootstrapResult:
        """function handle."""
        try:
            result = self._bootstrap.ensure_minimum_setup(tenant_id=command.tenant_id)
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
