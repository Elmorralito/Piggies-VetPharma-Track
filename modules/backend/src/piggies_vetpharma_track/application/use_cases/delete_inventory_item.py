"""Hard-delete an unused catalog item."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import CatalogWriter
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import CATALOG_MANAGE


@dataclass(frozen=True, slots=True)
class DeleteInventoryItemCommand:
    """Identify the inventory item to hard-delete; optional replacement for dependents."""

    item_id: UUID
    replacement_item_id: UUID | None = None


class DeleteInventoryItemHandler:
    """Hard-delete a catalog item, optionally repointing dependents first."""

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
        command: DeleteInventoryItemCommand,
    ) -> None:
        """Require catalog.manage, then delete (with optional repoint)."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            CATALOG_MANAGE,
        )
        try:
            self._writer.delete_item(
                tenant_id=context.tenant_id,
                item_id=command.item_id,
                replacement_item_id=command.replacement_item_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
