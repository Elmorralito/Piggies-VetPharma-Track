"""Initiate a stock transfer header with no ledger legs (FR-5.1 / NFR-4.3)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.stock_transfer import (
    InitiateStockTransferRequest,
    StockTransferSnapshot,
    StockTransferWriter,
    TransferQuantity,
    TransferRoute,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import TRANSFERS_MANAGE


@dataclass(frozen=True, slots=True)
class InitiateStockTransferCommand:
    """Application command: open an initiated transfer."""

    route: TransferRoute
    initiated_at: datetime
    actor_user_id: UUID | None = None


class InitiateStockTransferHandler:
    """Authorize at source site, then open the transfer header."""

    def __init__(
        self,
        *,
        writer: StockTransferWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        uom: UomCompatibilityService | None = None,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow
        self._uom = uom

    def handle(
        self,
        *,
        context: AuthContext,
        command: InitiateStockTransferCommand,
    ) -> StockTransferSnapshot:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(bin_id=command.route.source_bin_id),
            ),
            TRANSFERS_MANAGE,
        )
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(
                location=LocationScopeRef(bin_id=command.route.destination_bin_id),
            ),
            TRANSFERS_MANAGE,
        )
        route = command.route
        if self._uom is not None:
            resolved, is_feed = self._uom.resolve_for_bin(
                tenant_id=context.tenant_id,
                item_id=route.item_id,
                bin_id=route.destination_bin_id,
                quantity=route.amount.quantity,
                quantity_uom=route.amount.quantity_uom,
                operation="transfer_in",
            )
            snapshot_entry = is_feed or resolved.entered_uom != resolved.base_uom
            route = replace(
                route,
                amount=TransferQuantity(
                    quantity=resolved.base_quantity,
                    quantity_uom=resolved.base_uom,
                    entered_quantity=resolved.entered_quantity if snapshot_entry else None,
                    entered_uom=resolved.entered_uom if snapshot_entry else None,
                    conversion_factor=resolved.conversion_factor if snapshot_entry else None,
                ),
            )
        try:
            result = self._writer.initiate(
                tenant_id=context.tenant_id,
                request=InitiateStockTransferRequest(
                    route=route,
                    initiated_at=command.initiated_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
