"""Port for searching append-only ledger transactions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.search.filters import DateBound


@dataclass(frozen=True, slots=True)
class LedgerTransactionHit:  # pylint: disable=too-many-instance-attributes
    """One searchable ledger row with display context."""

    transaction_id: UUID
    movement_type: str
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    item_id: UUID
    item_code: str
    item_name: str
    bin_id: UUID
    bin_code: str
    lot_id: UUID | None
    lot_code: str | None
    actor_user_id: UUID | None
    actor_email: str | None
    actor_display_name: str | None
    already_corrected: bool


@dataclass(frozen=True, slots=True)
class LedgerTransactionSearchQuery:  # pylint: disable=too-many-instance-attributes
    """Free-text + optional structured filters for ledger search."""

    q: str
    movement_types: tuple[str, ...] = ()
    site_ids: tuple[UUID, ...] | None = None
    # Rank rows at this bin first; rows elsewhere still appear (bias, not filter).
    prefer_bin_id: UUID | None = None
    # Correction rows are excluded for correction picking; global search includes them.
    include_corrections: bool = False
    author_user_id: UUID | None = None
    author_q: str | None = None
    created_bounds: tuple[DateBound, ...] = ()
    limit: int = 20


class LedgerTransactionQuery(Protocol):
    """Read ledger rows for correction picking."""

    def search(
        self,
        *,
        tenant_id: UUID,
        query: LedgerTransactionSearchQuery,
    ) -> Sequence[LedgerTransactionHit]:
        """Return ranked matches (most recent first within relevance)."""
