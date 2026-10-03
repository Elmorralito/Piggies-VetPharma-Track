"""Open a physical inventory count at a bin (FR-6.1 / NFR-4.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    InventoryCountSnapshot,
    InventoryCountWriter,
    OpenInventoryCountRequest,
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
class OpenInventoryCountCommand:
    """Application command: open a count header."""

    bin_id: UUID
    opened_at: datetime
    actor_user_id: UUID | None = None


class OpenInventoryCountHandler:
    """Authorize at the bin's site, then open the count."""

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
        command: OpenInventoryCountCommand,
    ) -> InventoryCountSnapshot:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
            COUNTS_MANAGE,
        )
        try:
            result = self._writer.open(
                tenant_id=context.tenant_id,
                request=OpenInventoryCountRequest(
                    bin_id=command.bin_id,
                    opened_at=command.opened_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
