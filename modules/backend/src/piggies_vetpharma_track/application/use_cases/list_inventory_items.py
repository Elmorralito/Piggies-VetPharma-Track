"""List inventory items with opaque cursor pagination (FR-9.3)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import (
    CatalogQuery,
    InventoryItemSummary,
)
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class ListInventoryItemsCommand:
    """class ListInventoryItemsCommand."""

    limit: int = 50
    cursor: str | None = None
    include_inactive: bool = False
    q: str | None = None
    tag: str | None = None


class ListInventoryItemsHandler:
    """Forward-paginated catalog listing."""

    def __init__(self, *, catalog: CatalogQuery) -> None:
        self._catalog = catalog

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: ListInventoryItemsCommand,
    ) -> PageResult[InventoryItemSummary]:
        """function handle."""
        return self._catalog.list_items(
            tenant_id=tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            include_inactive=command.include_inactive,
            q=command.q,
            tag=command.tag,
        )
