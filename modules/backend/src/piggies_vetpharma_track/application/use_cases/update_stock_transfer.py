"""Update an initiated stock transfer header (FR-5.1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.stock_transfer import (
    StockTransferSnapshot,
    StockTransferWriter,
    UpdateStockTransferRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import TRANSFERS_MANAGE


@dataclass(frozen=True, slots=True)
class UpdateStockTransferCommand:
    """Patch destination and/or initiated_at while status is initiated."""

    transfer_id: UUID
    destination_bin_id: UUID | None = None
    initiated_at: datetime | None = None


class UpdateStockTransferHandler:
    """Authorize at source (and new destination when set), then update header."""

    def __init__(
        self,
        *,
        writer: StockTransferWriter,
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
        command: UpdateStockTransferCommand,
    ) -> StockTransferSnapshot:
        """function handle."""
        existing = self._writer.get(tenant_id=context.tenant_id, transfer_id=command.transfer_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(bin_id=existing.route.source_bin_id),
            ),
            TRANSFERS_MANAGE,
        )
        dest = command.destination_bin_id or existing.route.destination_bin_id
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=dest)),
            TRANSFERS_MANAGE,
        )
        try:
            result = self._writer.update(
                tenant_id=context.tenant_id,
                request=UpdateStockTransferRequest(
                    transfer_id=command.transfer_id,
                    destination_bin_id=command.destination_bin_id,
                    initiated_at=command.initiated_at,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
