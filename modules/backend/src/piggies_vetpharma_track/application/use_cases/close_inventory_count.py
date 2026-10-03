"""Close an inventory count and snapshot expected ledger quantities (FR-6.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    CloseInventoryCountRequest,
    InventoryCountSnapshot,
    InventoryCountWriter,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import COUNTS_MANAGE


@dataclass(frozen=True, slots=True)
class CloseInventoryCountCommand:
    """Application command: close and lock a count."""

    count_id: UUID
    closed_at: datetime
    closed_by_user_id: UUID | None = None


class CloseInventoryCountHandler:
    """Authorize at the count's site, then close inside one Unit of Work."""

    def __init__(
        self,
        *,
        writer: InventoryCountWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: CloseInventoryCountCommand,
    ) -> InventoryCountSnapshot:
        """function handle."""
        current = self._writer.get(
            tenant_id=context.tenant_id,
            count_id=command.count_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=current.bin_id)),
            COUNTS_MANAGE,
        )
        try:
            result = self._writer.close(
                tenant_id=context.tenant_id,
                request=CloseInventoryCountRequest(
                    count_id=command.count_id,
                    closed_at=command.closed_at,
                    closed_by_user_id=command.closed_by_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
