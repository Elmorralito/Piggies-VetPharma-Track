"""Search inventory items for working-stock / catalog typeahead."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_item_query import (
    InventoryItemQuery,
    InventoryItemSearchHit,
    InventoryItemSearchQuery,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext


@dataclass(frozen=True, slots=True)
class SearchInventoryItemsCommand:
    """Free-text item search, optionally scoped to a working bin for on-hand."""

    q: str
    bin_id: UUID | None = None
    limit: int = 20


class SearchInventoryItemsHandler:
    """Tenant-scoped catalog search with optional bin balances."""

    def __init__(self, *, items: InventoryItemQuery) -> None:
        self._items = items

    def handle(
        self,
        context: AuthContext,
        command: SearchInventoryItemsCommand,
    ) -> tuple[InventoryItemSearchHit, ...]:
        """function handle."""
        q = command.q.strip()
        if len(q) < 1:
            return ()

        hits = self._items.search(
            tenant_id=context.tenant_id,
            query=InventoryItemSearchQuery(
                q=q,
                bin_id=command.bin_id,
                limit=command.limit,
            ),
        )
        return tuple(hits)
