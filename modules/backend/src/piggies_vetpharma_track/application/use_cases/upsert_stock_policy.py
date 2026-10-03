"""Upsert stock-policy inputs and return derived reorder point (FR-7.1)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.stock_policy import (
    StockPolicySnapshot,
    StockPolicyWriter,
    UpsertStockPolicyRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import REPLENISHMENT_MANAGE


@dataclass(frozen=True, slots=True)
class UpsertStockPolicyCommand:
    """Application command for stock-policy upsert."""

    item_id: UUID
    bin_id: UUID
    average_daily_demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal
    quantity_uom: str
    is_active: bool = True


class UpsertStockPolicyHandler:
    """Authorize at the bin's site, then upsert stock-policy inside one UoW."""

    def __init__(
        self,
        *,
        writer: StockPolicyWriter,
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
        command: UpsertStockPolicyCommand,
    ) -> StockPolicySnapshot:
        """function handle."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
            REPLENISHMENT_MANAGE,
        )
        try:
            result = self._writer.upsert(
                tenant_id=context.tenant_id,
                request=UpsertStockPolicyRequest(
                    item_id=command.item_id,
                    bin_id=command.bin_id,
                    average_daily_demand=command.average_daily_demand,
                    lead_time_days=command.lead_time_days,
                    safety_stock=command.safety_stock,
                    quantity_uom=command.quantity_uom,
                    is_active=command.is_active,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
