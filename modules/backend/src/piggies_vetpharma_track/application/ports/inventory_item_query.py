"""Port for holistic inventory-item / working-stock search."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.search.filters import DateBound


@dataclass(frozen=True, slots=True)
class InventoryItemSearchHit:  # pylint: disable=too-many-instance-attributes
    """One catalog row with optional on-hand context for a working bin."""

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    base_uom: str
    supplier_sku: str | None
    supplier_code: str | None
    supplier_name: str | None
    product_code: str | None
    product_name: str | None
    active_ingredient: str | None
    quantity_on_hand: Decimal | None
    quantity_uom: str | None
    matched_lot_code: str | None
    actor_email: str | None = None
    actor_display_name: str | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class InventoryItemSearchQuery:  # pylint: disable=too-many-instance-attributes
    """Free-text + optional bin scope for on-hand-aware item search."""

    q: str
    bin_id: UUID | None = None
    item_classes: tuple[str, ...] = ()
    # Sites whose bins may contribute on-hand / lot context when ``bin_id`` is
    # unset. ``None`` means tenant-wide; an empty tuple hides all balances.
    site_ids: tuple[UUID, ...] | None = None
    author_user_id: UUID | None = None
    author_q: str | None = None
    created_bounds: tuple[DateBound, ...] = ()
    deleted_bounds: tuple[DateBound, ...] = ()
    deleted_presence: bool | None = None
    limit: int = 20


class InventoryItemQuery(Protocol):
    """Read catalog rows for typeahead picking."""

    def search(
        self,
        *,
        tenant_id: UUID,
        query: InventoryItemSearchQuery,
    ) -> Sequence[InventoryItemSearchHit]:
        """Return matches ranked with on-hand first when ``bin_id`` is set."""
