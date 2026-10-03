"""Complete a stock transfer atomically with both ledger legs (FR-5.2 / NFR-4.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.stock_transfer import (
    CompleteStockTransferRequest,
    StockTransferSnapshot,
    StockTransferWriter,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import TRANSFERS_MANAGE


@dataclass(frozen=True, slots=True)
class CompleteStockTransferCommand:
    """Application command: complete an initiated transfer."""

    transfer_id: UUID
    completed_at: datetime
    actor_user_id: UUID | None = None


class CompleteStockTransferHandler:
    """Authorize at source site, then complete both ledger legs in one UoW."""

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
        command: CompleteStockTransferCommand,
    ) -> StockTransferSnapshot:
        """function handle."""
        current = self._writer.get(
            tenant_id=context.tenant_id,
            transfer_id=command.transfer_id,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(bin_id=current.route.source_bin_id),
            ),
            TRANSFERS_MANAGE,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(bin_id=current.route.destination_bin_id),
            ),
            TRANSFERS_MANAGE,
        )
        try:
            result = self._writer.complete(
                tenant_id=context.tenant_id,
                request=CompleteStockTransferRequest(
                    transfer_id=command.transfer_id,
                    completed_at=command.completed_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
