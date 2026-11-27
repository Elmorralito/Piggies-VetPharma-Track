"""Search inventory items for working-stock / catalog typeahead."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_item_query import (
    InventoryItemQuery,
    InventoryItemSearchHit,
    InventoryItemSearchQuery,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.query_stock import BIN_STOCK_READ_PERMISSIONS
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import (
    COMPLIANCE_READ,
    LEDGER_READ,
    PROCUREMENT_REQUEST_READ,
    PROCUREMENT_SUPPLIER_READ,
)

_ITEM_SEARCH_PERMISSIONS: tuple[str, ...] = tuple(
    PROCUREMENT_SUPPLIER_READ
    | PROCUREMENT_REQUEST_READ
    | frozenset(BIN_STOCK_READ_PERMISSIONS)
    | frozenset({COMPLIANCE_READ, LEDGER_READ})
)


@dataclass(frozen=True, slots=True)
class SearchInventoryItemsCommand:
    """Free-text item search, optionally scoped to a working bin for on-hand."""

    q: str
    bin_id: UUID | None = None
    limit: int = 20


class SearchInventoryItemsHandler:
    """Tenant-scoped catalog search with permission + bin site-scope enforcement."""

    def __init__(
        self,
        *,
        items: InventoryItemQuery,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._items = items
        self._authorizer = authorizer

    def handle(
        self,
        context: AuthContext,
        command: SearchInventoryItemsCommand,
    ) -> tuple[InventoryItemSearchHit, ...]:
        """function handle."""
        if command.bin_id is not None:
            self._authorizer.assert_any_permission(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
                BIN_STOCK_READ_PERMISSIONS,
            )
        else:
            self._authorizer.assert_any_permission_any_site(context, _ITEM_SEARCH_PERMISSIONS)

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
