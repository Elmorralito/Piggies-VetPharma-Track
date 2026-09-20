"""Get one inventory item with subtype fields (FR-2.1 / FR-2.2)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import CatalogQuery, InventoryItemDetail


@dataclass(frozen=True, slots=True)
class GetInventoryItemCommand:
    """class GetInventoryItemCommand."""

    item_id: UUID


class GetInventoryItemHandler:
    """class GetInventoryItemHandler."""

    def __init__(self, *, catalog: CatalogQuery) -> None:
        self._catalog = catalog

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: GetInventoryItemCommand,
    ) -> InventoryItemDetail:
        """function handle."""
        return self._catalog.get_item(tenant_id=tenant_id, item_id=command.item_id)
