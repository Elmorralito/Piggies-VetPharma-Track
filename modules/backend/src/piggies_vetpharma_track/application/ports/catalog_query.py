"""Port for inventory catalog list queries (FR-2.4 / FR-9.3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class InventoryItemSummary:
    """One catalog row for list responses."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool


class CatalogQuery(Protocol):
    """Tenant-scoped catalog reads with opaque cursor pagination."""

    def list_items(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_inactive: bool = False,
    ) -> PageResult[InventoryItemSummary]:
        """Return one page of items ordered by (code, id)."""
