"""Create a catalog item with class-specific subtype (FR-2.1 / FR-2.2)."""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.catalog_query import (
    CatalogWriter,
    CreateInventoryItemRequest,
    InventoryItemDetail,
    MedicalProductAttributes,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext


@dataclass(frozen=True, slots=True)
class CreateInventoryItemCommand:
    """class CreateInventoryItemCommand."""

    code: str
    name: str
    item_class: str
    base_uom: str
    medical: MedicalProductAttributes | None = None


class CreateInventoryItemHandler:
    """class CreateInventoryItemHandler."""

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
        command: CreateInventoryItemCommand,
    ) -> InventoryItemDetail:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(context)
        try:
            result = self._writer.create_item(
                tenant_id=context.tenant_id,
                request=CreateInventoryItemRequest(
                    code=command.code,
                    name=command.name,
                    item_class=command.item_class,
                    base_uom=command.base_uom,
                    medical=command.medical,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
