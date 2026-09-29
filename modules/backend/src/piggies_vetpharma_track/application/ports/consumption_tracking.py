"""Port: per-period ordered/received/consumed totals for the tracking read model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TrackingScope:  # pylint: disable=too-many-instance-attributes
    """One item at one site (periods bucketed in the site's timezone)."""

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    site_name: str
    site_timezone: str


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
        """Everything that entered the site in the period."""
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
        site_id: UUID | None = None,
        item_id: UUID | None = None,
    ) -> tuple[TrackingPeriodTotal, ...]:
        """Totals per item/site/period for movements in ``[since, until]``."""

    def first_activity_dates(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID | None = None,
        item_id: UUID | None = None,
    ) -> dict[tuple[UUID, UUID], date]:
        """Earliest site-local date of any tracked movement or PO confirmation, keyed by (item_id, site_id)."""
