"""Port for unified multi-entity operational search."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.search.filters import DateBound


@dataclass(frozen=True, slots=True)
class GlobalSearchHit:  # pylint: disable=too-many-instance-attributes
    """One typed, actionable result from any searchable entity."""

    kind: str
    id: UUID
    title: str
    subtitle: str
    occurred_at: datetime | None = None
    status: str | None = None
    site_id: UUID | None = None
    item_id: UUID | None = None
    bin_id: UUID | None = None
    quantity: Decimal | None = None
    quantity_uom: str | None = None
    actor_email: str | None = None
    actor_display_name: str | None = None
    flags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class GlobalSearchQuery:  # pylint: disable=too-many-instance-attributes
    """Residual free text plus scoping for one entity searcher."""

    q: str
    bin_id: UUID | None = None
    site_ids: tuple[UUID, ...] | None = None
    # Hard author filter: exact user id (``author:me``) wins over substring.
    author_user_id: UUID | None = None
    author_q: str | None = None
    created_bounds: tuple[DateBound, ...] = ()
    deleted_bounds: tuple[DateBound, ...] = ()
    # None = hide deleted (default); True/False from ``deleted:true`` / ``deleted:false``.
    deleted_presence: bool | None = None
    limit: int = 20


class GlobalSearchSource(Protocol):
    """One entity kind that can answer a scoped free-text query."""

    @property
    def kind(self) -> str:
        """Kind code this source produces."""

    def search(
        self,
        *,
        tenant_id: UUID,
        query: GlobalSearchQuery,
    ) -> Sequence[GlobalSearchHit]:
        """Return matches for this kind; empty when nothing applies."""
