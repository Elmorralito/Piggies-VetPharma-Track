"""Port: ledger and purchase-order facts behind the Insights reads.

Every method takes an already-scoped ``FactFilter`` and returns plain rows. The
adapter owns the SQL; nothing here is stored, every figure is derived from the
append-only ledger and the purchase orders at request time.

Money is always returned per currency and is never summed across currencies. A
leg whose lot has no receipt cost comes back with ``currency=None`` so it can be
counted as uncosted instead of being priced at zero.
"""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.insights import FactFilter
from piggies_vetpharma_track.domain.insights.fx import ValuedSlice


@dataclass(frozen=True, slots=True)
class Group:
    """One bucket of a ``group_by``: a stable key plus a label."""

    key: str
    code: str
    name: str


ALL_GROUP = Group(key="all", code="all", name="All")


@dataclass(frozen=True, slots=True)
class MoneyRow:
    """An amount for one group in one currency. ``quantity`` is set only when the group is an item."""

    group: Group
    currency: str | None
    amount: Decimal
    quantity: Decimal | None
    movements: int


@dataclass(frozen=True, slots=True)
class SeriesRow:
    """An amount for one time bucket in one currency."""

    bucket_start: date
    currency: str | None
    amount: Decimal


@dataclass(frozen=True, slots=True)
class SpendResult:
    """Totals per group, plus an optional per-bucket series."""

    rows: tuple[MoneyRow, ...]
    series: tuple[SeriesRow, ...] = ()


@dataclass(frozen=True, slots=True)
class CatalogItemRow:
    """A registered product, whether or not it was ever bought."""

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    base_uom: str


@dataclass(frozen=True, slots=True)
class MonthlyPurchaseRow:
    """Confirmed purchase-order lines of one product in one calendar month and currency."""

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    quantity_uom: str
    month_start: date
    currency: str | None
    lines: int
    quantity: Decimal
    amount: Decimal


@dataclass(frozen=True, slots=True)
class WasteRow:
    """Waste for one group, split by the recorded reason."""

    group: Group
    reason_code: str | None
    currency: str | None
    amount: Decimal
    quantity: Decimal | None
    movements: int


@dataclass(frozen=True, slots=True)
class WasteResult:
    """Waste rows plus an optional per-bucket series."""

    rows: tuple[WasteRow, ...]
    series: tuple[SeriesRow, ...] = ()


@dataclass(frozen=True, slots=True)
class LedgerTotal:
    """Money of one movement type in one requested range and currency.

    Receipts are positive at what was paid; consumption and waste are positive at lot cost.
    """

    range_index: int
    movement_type: str
    currency: str | None
    amount: Decimal
    movements: int


@dataclass(frozen=True, slots=True)
class Place:
    """Where stock sits: an item at a site and barn."""

    item_id: UUID
    item_code: str
    item_name: str
    item_class: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    site_name: str
    barn_id: UUID
    barn_code: str
    barn_name: str
    stage_id: UUID | None = None
    stage_code: str | None = None
    stage_name: str | None = None


@dataclass(frozen=True, slots=True)
class StockRow:
    """On-hand quantity and its value for one place, in one currency."""

    place: Place
    currency: str | None
    quantity: Decimal
    value: Decimal


@dataclass(frozen=True, slots=True)
class QuantityRow:
    """Signed-out quantity (always positive) of one movement type for one place."""

    place: Place
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class PolicyRow:
    """Active stock policies of one item, summed over the bins of one place.

    Demand and safety stock add up across bins; the lead time is the longest one.
    """

    place: Place
    average_daily_demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal


@dataclass(frozen=True, slots=True)
class VarianceRow:
    """Purchase price variance for one group: what was paid versus what the order said."""

    group: Group
    currency: str
    variance: Decimal
    received_amount: Decimal
    receipts: int


@dataclass(frozen=True, slots=True)
class PriceRow:
    """Quantity-weighted average receipt cost of one item from one supplier in one bucket."""

    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    supplier: Group
    bucket_start: date
    currency: str
    average_cost: Decimal
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class ExpiryRollup:
    """How many lots, and their value, fall in one expiry bucket and currency.

    ``bucket`` is ``-2`` for a lot with no expiry date, ``-1`` for stock already expired,
    a boundary in days for lots inside it, and ``None`` for lots dated beyond every boundary.
    """

    bucket: int | None
    currency: str | None
    lots: int
    value: Decimal


@dataclass(frozen=True, slots=True)
class PurchaseLineFact:
    """One purchase-order line that was confirmed, received, or used in the window.

    Consumption and waste are ledger legs on lots that this line created, so the
    quantities are the use of this purchase, not a separate item total.
    ``received_unit_cost`` is the quantity-weighted cost of receipts in the window.
    """

    line_id: UUID
    purchase_order_id: UUID
    po_number: str
    line_number: int
    item_id: UUID
    item_code: str
    item_name: str
    quantity_uom: str
    site_id: UUID
    site_code: str
    supplier_id: UUID
    supplier_code: str
    supplier_name: str
    ordered_qty: Decimal
    ordered_unit_cost: Decimal
    currency: str
    received_qty: Decimal
    received_unit_cost: Decimal | None
    consumed_qty: Decimal
    wasted_qty: Decimal
    on_hand_qty: Decimal
    expiring_qty: Decimal
    receipt_movements: int = 0
    consumption_movements: int = 0
    waste_movements: int = 0
    received_to_date_qty: Decimal = Decimal(0)
    consumed_to_date_qty: Decimal = Decimal(0)


@dataclass(frozen=True, slots=True)
class LotRow:
    """A lot that still has stock, with its expiry and value."""

    lot_id: UUID
    lot_code: str
    place: Place
    expiry_date: date | None
    currency: str | None
    quantity: Decimal
    value: Decimal


class InsightsQuery(Protocol):  # pylint: disable=too-many-public-methods
    """Aggregate the ledger and purchase orders for management reads."""

    def received_spend(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
        bucket: str | None = None,
    ) -> SpendResult:
        """Receipt legs priced at what was paid. Supports barn grain."""

    def consumed_cost(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
        bucket: str | None = None,
    ) -> SpendResult:
        """Consumption legs priced at their lot's receipt cost."""

    def waste_cost(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
        bucket: str | None = None,
    ) -> WasteResult:
        """Waste legs priced at their lot's receipt cost, split by reason."""

    def committed_spend(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
        bucket: str | None = None,
    ) -> SpendResult:
        """Confirmed, non-cancelled purchase-order lines by confirmation date. Site grain only."""

    def monthly_purchases(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
    ) -> tuple[MonthlyPurchaseRow, ...]:
        """Confirmed, non-cancelled purchase-order lines per product, calendar month, and currency."""

    def catalog_items(self, *, tenant_id: UUID, scope: FactFilter) -> tuple[CatalogItemRow, ...]:
        """Every active registered product that the item filters of ``scope`` allow."""

    def ledger_totals(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        ranges: tuple[tuple[date, date], ...],
    ) -> tuple[LedgerTotal, ...]:
        """Receipt, consumption, and waste money per range in one ledger pass. Ranges must not overlap."""

    def valued_by_receipt_date(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
    ) -> tuple[ValuedSlice, ...]:
        """The same money as ledger totals, split by the receipt date used to pick an FX rate."""

    def ledger_series(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        bucket: str,
        movement_types: tuple[str, ...],
    ) -> dict[str, tuple[SeriesRow, ...]]:
        """Per-bucket money of each movement type, priced like :meth:`ledger_totals`, in one statement."""

    def stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        as_of: datetime,
    ) -> tuple[StockRow, ...]:
        """Stock per item, site, barn, and currency as of ``as_of``, valued at lot receipt cost."""

    def movement_quantities(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        movement_type: str,
    ) -> tuple[QuantityRow, ...]:
        """Absolute quantity of one movement type per item, site, and barn."""

    def stock_policies(self, *, tenant_id: UUID, scope: FactFilter) -> tuple[PolicyRow, ...]:
        """Active stock policies per item, site, and barn."""

    def price_variance(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
    ) -> tuple[VarianceRow, ...]:
        """Receipt cost against the order line's cost, same-currency lines only."""

    def price_trend(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        bucket: str,
    ) -> tuple[PriceRow, ...]:
        """Weighted average receipt cost per item, supplier, and bucket."""

    def expiry_rollups(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        as_of: datetime,
        today: date,
        boundaries: tuple[int, ...],
        limit: int,
        include_feed: bool = True,
        expiring_only: bool = False,
    ) -> tuple[tuple[ExpiryRollup, ...], tuple[LotRow, ...]]:
        """Bucket counts for one shared boundary list, and the first ``limit`` lots to act on."""

    def lots_on_hand(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        as_of: datetime,
    ) -> tuple[LotRow, ...]:
        """Lots with stock remaining, valued at their receipt cost."""

    def purchase_line_facts(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        as_of: datetime,
    ) -> tuple[PurchaseLineFact, ...]:
        """Every in-scope purchase-order line that touches the window, with use of its lots."""
