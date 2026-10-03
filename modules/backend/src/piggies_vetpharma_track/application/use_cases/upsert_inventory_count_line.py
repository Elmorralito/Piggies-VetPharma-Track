"""Upsert a counted quantity on an open inventory count (FR-6.1 / FR-6.3)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    InventoryCountSnapshot,
    InventoryCountWriter,
    UpsertInventoryCountLineRequest,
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
class UpsertInventoryCountLineCommand:
    """Application command: set counted qty for an item on an open count."""

    count_id: UUID
    item_id: UUID
    counted_qty: Decimal
    quantity_uom: str


class UpsertInventoryCountLineHandler:
    """Authorize at the count's site, then upsert the line inside one UoW."""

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
        command: UpsertInventoryCountLineCommand,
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
            result = self._writer.upsert_line(
                tenant_id=context.tenant_id,
                request=UpsertInventoryCountLineRequest(
                    count_id=command.count_id,
                    item_id=command.item_id,
                    counted_qty=command.counted_qty,
                    quantity_uom=command.quantity_uom,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
