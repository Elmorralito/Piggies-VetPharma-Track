"""Soft-deactivate a catalog item (FR-2.4)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import CatalogWriter, InventoryItemDetail
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import CATALOG_MANAGE


@dataclass(frozen=True, slots=True)
class DeactivateInventoryItemCommand:
    """class DeactivateInventoryItemCommand."""

    item_id: UUID


class DeactivateInventoryItemHandler:
    """class DeactivateInventoryItemHandler."""

    def __init__(
        self,
        *,
        writer: CatalogWriter,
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
        command: DeactivateInventoryItemCommand,
    ) -> InventoryItemDetail:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            CATALOG_MANAGE,
        )
        try:
            result = self._writer.deactivate_item(
                tenant_id=context.tenant_id,
                item_id=command.item_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
