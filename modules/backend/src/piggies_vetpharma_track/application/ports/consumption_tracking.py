"""Port: per-period ordered/received/consumed totals for the tracking read model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.insights import FactFilter

GRAIN_SITE = "site"
GRAIN_BARN = "barn"
TRACKING_GRAINS: tuple[str, ...] = (GRAIN_SITE, GRAIN_BARN)


@dataclass(frozen=True, slots=True)
class TrackingScope:  # pylint: disable=too-many-instance-attributes
    """One item at one site, or at one barn of that site (periods bucketed in the site's timezone)."""

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    site_name: str
    site_timezone: str
    item_class: str = ""
    barn_id: UUID | None = None
    barn_code: str | None = None
    barn_name: str | None = None

    @property
    def key(self) -> tuple[UUID, UUID]:
        """``(item, place)``: the barn at barn grain, otherwise the site."""
        return (self.item_id, self.barn_id or self.site_id)


@dataclass(frozen=True, slots=True)
class TrackingPeriodTotal:
    """Ordered (confirmed POs), received (supplier receipts + transfers in), and consumed quantity in one period."""

    scope: TrackingScope
    period_start: date
    ordered: Decimal
    consumed: Decimal
    received_from_suppliers: Decimal
    received_from_transfers: Decimal

    @property
    def received(self) -> Decimal:
        """Everything that entered the place in the period."""
        return self.received_from_suppliers + self.received_from_transfers


class ConsumptionTrackingQuery(Protocol):
    """Aggregate confirmed purchase-order lines and consumption/receipt/transfer-in ledger movements."""

    def period_totals(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        granularity: str,
        since: datetime,
        until: datetime,
        scope: FactFilter,
        grain: str = GRAIN_SITE,
    ) -> tuple[TrackingPeriodTotal, ...]:
        """Totals per item/place/period for movements in ``[since, until]``, inside ``scope``.

        At barn grain purchase orders (site grain) are not read, so ``ordered`` is zero, and a
        transfer from another barn of the same site counts as received.
        """

    def first_activity_dates(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        grain: str = GRAIN_SITE,
        as_of: datetime | None = None,
    ) -> dict[tuple[UUID, UUID], date]:
        """Earliest site-local date of any tracked movement or PO confirmation, keyed by ``TrackingScope.key``.

        ``as_of`` lets one ledger pass also serve :meth:`on_hand_by_place` for the same request.
        """

    def on_hand_by_place(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        grain: str,
        as_of: datetime,
    ) -> dict[tuple[UUID, UUID], Decimal]:
        """Signed quantity on hand at ``as_of`` per item and place, keyed by ``TrackingScope.key``."""

    def pending_drafts(self, *, tenant_id: UUID, scope: FactFilter) -> int:
        """Replenishment drafts awaiting a decision for bins inside ``scope``."""
