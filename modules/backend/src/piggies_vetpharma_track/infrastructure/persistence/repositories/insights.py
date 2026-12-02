"""SQLAlchemy adapter for the Insights facts.

Cost is never stored. A lot's cost is derived from its receipt leg (DEC-5 makes a
lot without one impossible) and joined to every later leg of that lot, so stock,
consumption, and waste are priced at what was actually paid. Dates are bucketed in
each site's local time, like the consumption tracker.

A leg that a linked correction fully reversed is left out together with its correction
(an ``adjustment``), so the pair nets to nothing in the original period. Stock and lot
balances sum every leg and net corrections on their own.
"""

# pylint: disable=assignment-from-no-return,too-many-locals,too-many-lines

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, NamedTuple
from typing import cast as typing_cast
from uuid import UUID

from sqlalchemy import (
    CTE,
    ColumnElement,
    Date,
    DateTime,
    String,
    and_,
    case,
    cast,
    column,
    exists,
    func,
    literal_column,
    or_,
    select,
    table,
    text,
)
from sqlalchemy.orm import Session, aliased

from piggies_vetpharma_track.application.ports.insights import (
    ALL_GROUP,
    CatalogItemRow,
    ExpiryRollup,
    Group,
    LedgerTotal,
    LotRow,
    MoneyRow,
    MonthlyPurchaseRow,
    Place,
    PolicyRow,
    PriceRow,
    PurchaseLineFact,
    QuantityRow,
    SeriesRow,
    SpendResult,
    StockRow,
    VarianceRow,
    WasteResult,
    WasteRow,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT
from piggies_vetpharma_track.domain.insights import BUCKETS, GROUP_BY_NONE, FactFilter
from piggies_vetpharma_track.domain.insights.fx import ValuedSlice
from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
    MOVEMENT_TYPE_WASTE,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem, ProductionStage
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineReceipt,
    Supplier,
)
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import StockPolicy

_ZERO = Decimal(0)
_UNSPECIFIED_REASON = "unspecified"

_LEG_GROUPS = frozenset({"site", "barn", "stage", "item", "item_class", "supplier"})
_ORDER_GROUPS = frozenset({"site", "item", "item_class", "supplier"})


def _text(column: Any) -> ColumnElement[str]:
    return cast(column, String)


def _utc_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """Coarse UTC window that always contains the site-local range (zones sit within ±14 h)."""
    return (
        datetime.combine(start - timedelta(days=1), time.min, tzinfo=UTC),
        datetime.combine(end + timedelta(days=2), time.min, tzinfo=UTC),
    )


def _local(timestamp: Any) -> ColumnElement[Any]:
    return func.timezone(Site.timezone, timestamp)


def _local_date(timestamp: Any) -> ColumnElement[Any]:
    return cast(_local(timestamp), Date)


def _purchase_day() -> ColumnElement[Any]:
    """Supplier invoice day; confirmation day only when the order has no invoice date."""
    return func.coalesce(PurchaseOrder.invoice_date, _local_date(PurchaseOrder.confirmed_at))


def _bucket(bucket: str, timestamp: Any) -> ColumnElement[Any]:
    if bucket not in BUCKETS:
        raise ValueError(f"unknown bucket: {bucket}")
    # Validated literal: a bound parameter would render differently in SELECT and GROUP BY.
    return cast(func.date_trunc(literal_column(f"'{bucket}'"), _local(timestamp)), Date)


def _day_bucket(bucket: str, day: ColumnElement[Any]) -> ColumnElement[Any]:
    """Truncate a calendar day (invoice/purchase date) into a Insights bucket."""
    if bucket not in BUCKETS:
        raise ValueError(f"unknown bucket: {bucket}")
    return cast(
        func.date_trunc(literal_column(f"'{bucket}'"), cast(day, DateTime(timezone=False))),
        Date,
    )


def _stage(*, with_nodes: bool) -> ColumnElement[Any]:
    """Effective production stage: the nearest node that sets one."""
    if with_nodes:
        return func.coalesce(
            Bin.production_stage_id,
            Pen.production_stage_id,
            Barn.production_stage_id,
            Site.production_stage_id,
        )
    return typing_cast("ColumnElement[Any]", Site.production_stage_id)


def place_predicates(scope: FactFilter) -> list[ColumnElement[bool]]:
    """Filters on site, barn, item, and effective stage. Needs the bin → site and item joins."""
    found: list[ColumnElement[bool]] = []
    if scope.site_ids is not None:
        found.append(Site.id.in_(scope.site_ids))
    if scope.barn_ids is not None:
        found.append(Barn.id.in_(scope.barn_ids))
    found.extend(item_predicates(scope))
    if scope.stage_ids is not None:
        found.append(_stage(with_nodes=True).in_(scope.stage_ids))
    return found


def item_predicates(scope: FactFilter) -> list[ColumnElement[bool]]:
    """Filters on the item, its class, and its reference product. Needs the item join."""
    found: list[ColumnElement[bool]] = []
    if scope.item_ids is not None:
        found.append(InventoryItem.id.in_(scope.item_ids))
    if scope.item_classes is not None:
        found.append(InventoryItem.item_class.in_(scope.item_classes))
    if scope.reference_product_ids is not None:
        found.append(InventoryItem.reference_product_id.in_(scope.reference_product_ids))
    return found


def currency_predicate(column: Any, scope: FactFilter) -> list[ColumnElement[bool]]:
    """Optional request filter: keep only rows priced in ``scope.currency``."""
    if scope.currency is None:
        return []
    return [column == scope.currency]


def lot_supplier_in(supplier_ids: tuple[UUID, ...]) -> ColumnElement[bool]:
    """A ledger leg whose lot was bought from one of ``supplier_ids`` (lot → PO line → PO)."""
    lot, line, order = aliased(InventoryLot), aliased(PurchaseOrderLine), aliased(PurchaseOrder)
    return exists(
        select(lot.id)
        .join(line, and_(line.tenant_id == lot.tenant_id, line.id == lot.purchase_order_line_id))
        .join(order, and_(order.tenant_id == line.tenant_id, order.id == line.purchase_order_id))
        .where(
            lot.tenant_id == InputTransaction.tenant_id,
            lot.id == InputTransaction.lot_id,
            order.supplier_id.in_(supplier_ids),
        )
    )


def not_reversed(tenant_id: UUID) -> ColumnElement[bool]:
    """A ledger leg that no linked correction reversed. Count-driven adjustments are not reversals.

    Uncorrelated on purpose: Postgres hashes the (small) set of corrected ids once. A correlated
    NOT EXISTS is planned as an anti-join that hashes every leg, because row-level security hides
    how few corrections there are.
    """
    correction = aliased(InputTransaction)
    return InputTransaction.id.not_in(
        select(correction.corrects_transaction_id).where(
            correction.tenant_id == tenant_id,
            correction.corrects_transaction_id.is_not(None),
            correction.source_count_line_id.is_(None),
        )
    )


def _stage_group() -> tuple[ColumnElement[Any], ColumnElement[Any], ColumnElement[Any]]:
    """The effective stage of a leg's bin, with a placeholder for places that set none."""
    return (
        func.coalesce(_text(ProductionStage.id), literal_column("'none'")),
        func.coalesce(ProductionStage.code, literal_column("'none'")),
        func.coalesce(ProductionStage.name, literal_column("'No stage'")),
    )


def _supplier_group() -> tuple[ColumnElement[Any], ColumnElement[Any], ColumnElement[Any]]:
    return (
        func.coalesce(_text(Supplier.id), literal_column("'none'")),
        func.coalesce(Supplier.code, literal_column("'none'")),
        func.coalesce(Supplier.name, literal_column("'No supplier'")),
    )


def _group_columns(group_by: str, *, legs: bool) -> tuple[ColumnElement[Any], ...]:
    """``(key, code, name)`` expressions for ``group_by``. Empty for no grouping."""
    allowed = _LEG_GROUPS if legs else _ORDER_GROUPS
    if group_by == GROUP_BY_NONE:
        return ()
    if group_by not in allowed:
        raise ValueError(f"group_by {group_by!r} is not available for this read")
    if group_by == "supplier":
        return _supplier_group()
    if group_by == "stage":
        return _stage_group()
    columns: dict[str, tuple[Any, Any, Any]] = {
        "site": (Site.id, Site.code, Site.name),
        "barn": (Barn.id, Barn.code, Barn.name),
        "item": (InventoryItem.id, InventoryItem.code, InventoryItem.name),
        "item_class": (InventoryItem.item_class, InventoryItem.item_class, InventoryItem.item_class),
    }
    key, code, name = columns[group_by]
    return (_text(key), code, name)


def _group_of(row: Any, group_by: str) -> Group:
    if group_by == GROUP_BY_NONE:
        return ALL_GROUP
    return Group(key=row.group_key, code=row.group_code, name=row.group_name)


def _labelled(columns: tuple[ColumnElement[Any], ...]) -> tuple[ColumnElement[Any], ...]:
    names = ("group_key", "group_code", "group_name")
    return tuple(column.label(name) for column, name in zip(columns, names, strict=False))


def _place_columns() -> tuple[ColumnElement[Any], ...]:
    return (
        InventoryItem.id.label("item_id"),
        InventoryItem.code.label("item_code"),
        InventoryItem.name.label("item_name"),
        InventoryItem.item_class.label("item_class"),
        InventoryItem.base_uom.label("quantity_uom"),
        Site.id.label("site_id"),
        Site.code.label("site_code"),
        Site.name.label("site_name"),
        Barn.id.label("barn_id"),
        Barn.code.label("barn_code"),
        Barn.name.label("barn_name"),
        ProductionStage.id.label("stage_id"),
        ProductionStage.code.label("stage_code"),
        ProductionStage.name.label("stage_name"),
    )


def _with_stage(stmt: Any, tenant: Any) -> Any:
    """Outer-join the effective production stage of the bin (needs the bin → site joins)."""
    return stmt.outerjoin(
        ProductionStage,
        and_(ProductionStage.tenant_id == tenant, ProductionStage.id == _stage(with_nodes=True)),
    )


def _place(row: Any) -> Place:
    return Place(
        item_id=row.item_id,
        item_code=row.item_code,
        item_name=row.item_name,
        item_class=row.item_class,
        quantity_uom=row.quantity_uom,
        site_id=row.site_id,
        site_code=row.site_code,
        site_name=row.site_name,
        barn_id=row.barn_id,
        barn_code=row.barn_code,
        barn_name=row.barn_name,
        stage_id=row.stage_id,
        stage_code=row.stage_code,
        stage_name=row.stage_name,
    )


def _lot_cost(tenant_id: UUID) -> CTE:
    """One row per lot: quantity-weighted receipt cost and its currency."""
    receipt = InputTransaction
    return (
        select(
            receipt.tenant_id.label("tenant_id"),
            receipt.lot_id.label("lot_id"),
            (func.sum(receipt.quantity * receipt.unit_cost) / func.nullif(func.sum(receipt.quantity), 0)).label(
                "unit_cost"
            ),
            func.min(receipt.currency).label("currency"),
            func.min(cast(func.timezone(literal_column("'UTC'"), receipt.occurred_at), Date)).label("receipt_on"),
        )
        .where(receipt.tenant_id == tenant_id, receipt.movement_type == MOVEMENT_TYPE_RECEIPT)
        .group_by(receipt.tenant_id, receipt.lot_id)
        .cte("lot_cost")
    )


# One ledger pass per request, reused by stock and expiry. Rows are per item, bin, and lot.
_BALANCE_TABLE = table(
    "insight_balance",
    column("tenant_id"),
    column("item_id"),
    column("bin_id"),
    column("lot_id"),
    column("quantity"),
)


def tune_read_transaction(session: Session) -> None:
    """Planner settings for dashboard reads, for the current transaction only.

    The planner overestimates the ledger joins, so it JIT-compiles them: at 500k legs that
    costs more than the query itself. The per-lot aggregate also spills to disk at the
    default ``work_mem``.
    """
    session.execute(text("SET LOCAL jit = off"))
    session.execute(text("SET LOCAL work_mem = '32MB'"))


def _dec(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return _ZERO if value is None else Decimal(str(value))


class _Unlotted(NamedTuple):
    """The non-zero balance of legs without a lot at one place."""

    place: Place
    currency: str | None
    quantity: Decimal
    value: Decimal


@dataclass(frozen=True, slots=True)
class _PlaceNames:
    """Codes and names by id, to build a ``Place`` from the ids a wide read returns."""

    items: dict[Any, tuple[Any, ...]]  # code, name, class, base uom
    sites: dict[Any, tuple[Any, ...]]  # code, name
    barns: dict[Any, tuple[Any, ...]]
    stages: dict[Any, tuple[Any, ...]]

    def place(self, item_id: UUID, site_id: UUID, barn_id: UUID, stage_id: UUID | None) -> Place:
        """The place for these ids. A stage id is None where no node sets one."""
        item_code, item_name, item_class, quantity_uom = self.items[item_id]
        site_code, site_name = self.sites[site_id]
        barn_code, barn_name = self.barns[barn_id]
        stage_code, stage_name = self.stages[stage_id] if stage_id is not None else (None, None)
        return Place(
            item_id=item_id,
            item_code=item_code,
            item_name=item_name,
            item_class=item_class,
            quantity_uom=quantity_uom,
            site_id=site_id,
            site_code=site_code,
            site_name=site_name,
            barn_id=barn_id,
            barn_code=barn_code,
            barn_name=barn_name,
            stage_id=stage_id,
            stage_code=stage_code,
            stage_name=stage_name,
        )


@dataclass(frozen=True, slots=True)
class _Balances:
    """Every non-zero balance as of one instant: per lot, plus legs that carry no lot."""

    lots: tuple[LotRow, ...]
    unlotted: tuple[_Unlotted, ...]


class SqlAlchemyInsightsQuery:  # pylint: disable=too-many-public-methods
    """Ledger legs joined up the bin → site hierarchy, and purchase orders by destination site."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._balance_cache: dict[tuple[UUID, FactFilter, datetime], _Balances] = {}
        self._names_cache: dict[UUID, _PlaceNames] = {}
        self._balanced: tuple[UUID, datetime] | None = None
        tune_read_transaction(session)

    def _ensure_balances(self, tenant_id: UUID, as_of: datetime) -> Any:
        """Net quantity per item, bin, and lot, scanned once per request and kept for its transaction.

        Stock and expiry both need it, and at a few hundred thousand legs the scan costs more than
        everything done with the result.
        """
        if self._balanced == (tenant_id, as_of):
            return _BALANCE_TABLE
        self._session.execute(text("DROP TABLE IF EXISTS insight_balance"))
        self._session.execute(
            text(
                "CREATE TEMP TABLE insight_balance ON COMMIT DROP AS "
                "SELECT tenant_id, item_id, bin_id, lot_id, sum(quantity) AS quantity "
                "FROM input_transaction "
                "WHERE tenant_id = :tenant_id AND occurred_at <= :as_of "
                "GROUP BY tenant_id, item_id, bin_id, lot_id "
                "HAVING sum(quantity) <> 0"
            ),
            {"tenant_id": tenant_id, "as_of": as_of},
        )
        self._session.execute(text("ANALYZE insight_balance"))
        self._balanced = (tenant_id, as_of)
        return _BALANCE_TABLE

    # ------------------------------------------------------------------ ledger legs

    @staticmethod
    def _join_legs(  # pylint: disable=too-many-arguments
        stmt: Any,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        lot_cost: CTE | None = None,
        supplier: bool = False,
        lots: bool = False,
        lot_details: bool = False,
        source: Any = None,
    ) -> Any:
        """Join every leg (or every row of ``source``, such as per-lot balances) to its place and item, then filter.

        ``lots`` keeps only legs with a lot; ``lot_details`` joins the lot without dropping the others.
        ``source`` needs ``tenant_id``, ``item_id``, ``bin_id``, and ``lot_id`` columns.
        """
        legs: Any = source.c if source is not None else InputTransaction
        stmt = (
            stmt.select_from(source if source is not None else InputTransaction)
            .join(Bin, and_(Bin.tenant_id == legs.tenant_id, Bin.id == legs.bin_id))
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
            .join(
                InventoryItem,
                and_(InventoryItem.tenant_id == legs.tenant_id, InventoryItem.id == legs.item_id),
            )
        )
        stmt = _with_stage(stmt, legs.tenant_id)
        if lot_cost is not None:
            stmt = stmt.outerjoin(
                lot_cost,
                and_(lot_cost.c.tenant_id == legs.tenant_id, lot_cost.c.lot_id == legs.lot_id),
            )
        if lots or lot_details or supplier:
            lot_on = and_(InventoryLot.tenant_id == legs.tenant_id, InventoryLot.id == legs.lot_id)
            stmt = stmt.join(InventoryLot, lot_on) if lots else stmt.outerjoin(InventoryLot, lot_on)
        if supplier:
            stmt = (
                stmt.outerjoin(
                    PurchaseOrderLine,
                    and_(
                        PurchaseOrderLine.tenant_id == InventoryLot.tenant_id,
                        PurchaseOrderLine.id == InventoryLot.purchase_order_line_id,
                    ),
                )
                .outerjoin(
                    PurchaseOrder,
                    and_(
                        PurchaseOrder.tenant_id == PurchaseOrderLine.tenant_id,
                        PurchaseOrder.id == PurchaseOrderLine.purchase_order_id,
                    ),
                )
                .outerjoin(
                    Supplier,
                    and_(Supplier.tenant_id == PurchaseOrder.tenant_id, Supplier.id == PurchaseOrder.supplier_id),
                )
            )
        stmt = stmt.where(legs.tenant_id == tenant_id)
        return SqlAlchemyInsightsQuery._filter_legs(stmt, scope)

    @staticmethod
    def _filter_legs(stmt: Any, scope: FactFilter) -> Any:
        stmt = stmt.where(*place_predicates(scope))
        if scope.supplier_ids is not None:
            stmt = stmt.where(Supplier.id.in_(scope.supplier_ids))
        return stmt

    @staticmethod
    def _wants_supplier(scope: FactFilter, group_by: str = GROUP_BY_NONE) -> bool:
        return group_by == "supplier" or scope.supplier_ids is not None

    def _ledger_money(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
        bucket: str | None,
        movement_type: str,
        by_reason: bool = False,
    ) -> tuple[tuple[Any, ...], tuple[SeriesRow, ...]]:
        """Shared shape for receipts, consumption, and waste: amount per group and currency."""
        receipts = movement_type == MOVEMENT_TYPE_RECEIPT
        lot_cost = None if receipts else _lot_cost(tenant_id)
        sign = 1 if receipts else -1
        unit_cost = InputTransaction.unit_cost if receipts else lot_cost.c.unit_cost  # type: ignore[union-attr]
        currency = InputTransaction.currency if receipts else lot_cost.c.currency  # type: ignore[union-attr]
        amount = func.coalesce(func.sum(sign * InputTransaction.quantity * unit_cost), 0)
        low, high = _utc_bounds(start, end)
        supplier = self._wants_supplier(scope, group_by)

        def build(columns: tuple[ColumnElement[Any], ...]) -> Any:
            stmt = self._join_legs(
                select(*_labelled(columns), currency.label("currency"), amount.label("amount")),
                tenant_id=tenant_id,
                scope=scope,
                lot_cost=lot_cost,
                supplier=supplier,
            )
            return stmt.where(
                InputTransaction.movement_type == movement_type,
                not_reversed(tenant_id),
                InputTransaction.occurred_at >= low,
                InputTransaction.occurred_at < high,
                _local_date(InputTransaction.occurred_at) >= start,
                _local_date(InputTransaction.occurred_at) <= end,
                *currency_predicate(currency, scope),
            )

        group_columns = _group_columns(group_by, legs=True)
        reason = func.coalesce(InputTransaction.reason_code, literal_column(f"'{_UNSPECIFIED_REASON}'"))
        extra = sign * func.sum(InputTransaction.quantity) if group_by == "item" else literal_column("NULL::numeric")
        movements = func.count().label("movements")
        stmt = build(group_columns)
        stmt = stmt.add_columns(extra.label("quantity"), movements)
        stmt = stmt.group_by(*group_columns, currency)
        if by_reason:
            stmt = stmt.add_columns(reason.label("reason_code")).group_by(reason)
        rows = tuple(self._session.execute(stmt).all())

        series: tuple[SeriesRow, ...] = ()
        if bucket is not None:
            bucket_column = _bucket(bucket, InputTransaction.occurred_at)
            series_stmt = build(()).add_columns(bucket_column.label("bucket_start")).group_by(bucket_column, currency)
            series = tuple(
                SeriesRow(bucket_start=row.bucket_start, currency=row.currency, amount=_dec(row.amount))
                for row in self._session.execute(series_stmt).all()
            )
            series = tuple(sorted(series, key=lambda point: (point.bucket_start, point.currency or "")))
        return rows, series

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
        """Receipt legs priced at what was paid."""
        return self._spend(
            MOVEMENT_TYPE_RECEIPT,
            tenant_id=tenant_id,
            scope=scope,
            start=start,
            end=end,
            group_by=group_by,
            bucket=bucket,
        )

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
        return self._spend(
            MOVEMENT_TYPE_CONSUMPTION,
            tenant_id=tenant_id,
            scope=scope,
            start=start,
            end=end,
            group_by=group_by,
            bucket=bucket,
        )

    def _spend(  # pylint: disable=too-many-arguments
        self,
        movement_type: str,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
        bucket: str | None,
    ) -> SpendResult:
        found, series = self._ledger_money(
            tenant_id=tenant_id,
            scope=scope,
            start=start,
            end=end,
            group_by=group_by,
            bucket=bucket,
            movement_type=movement_type,
        )
        rows = tuple(
            MoneyRow(
                group=_group_of(row, group_by),
                currency=row.currency,
                amount=_dec(row.amount),
                quantity=None if row.quantity is None else _dec(row.quantity),
                movements=row.movements,
            )
            for row in found
        )
        return SpendResult(rows=rows, series=series)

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
        found, series = self._ledger_money(
            tenant_id=tenant_id,
            scope=scope,
            start=start,
            end=end,
            group_by=group_by,
            bucket=bucket,
            movement_type=MOVEMENT_TYPE_WASTE,
            by_reason=True,
        )
        rows = tuple(
            WasteRow(
                group=_group_of(row, group_by),
                reason_code=row.reason_code,
                currency=row.currency,
                amount=_dec(row.amount),
                quantity=None if row.quantity is None else _dec(row.quantity),
                movements=row.movements,
            )
            for row in found
        )
        return WasteResult(rows=rows, series=series)

    def _priced_legs(  # pylint: disable=too-many-arguments
        self,
        columns: tuple[ColumnElement[Any], ...],
        *,
        tenant_id: UUID,
        scope: FactFilter,
        windows: tuple[tuple[date, date], ...],
        movement_types: tuple[str, ...],
    ) -> Any:
        """Legs of several movement types inside any of ``windows``, with ``amount`` and ``currency``.

        Receipts are priced at what was paid, everything else at its lot's receipt cost, so
        one statement can carry spend, consumption, and waste.
        """
        lot_cost = _lot_cost(tenant_id)
        receipt = InputTransaction.movement_type == MOVEMENT_TYPE_RECEIPT
        amount = case(
            (receipt, InputTransaction.quantity * InputTransaction.unit_cost),
            else_=-InputTransaction.quantity * lot_cost.c.unit_cost,
        )
        currency = case((receipt, InputTransaction.currency), else_=lot_cost.c.currency)
        low, high = _utc_bounds(min(start for start, _ in windows), max(end for _, end in windows))
        local = _local_date(InputTransaction.occurred_at)
        stmt = self._join_legs(
            select(
                *columns,
                InputTransaction.movement_type.label("movement_type"),
                currency.label("priced_currency"),
                func.coalesce(func.sum(amount), 0).label("amount"),
                func.count().label("movements"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            lot_cost=lot_cost,
            supplier=self._wants_supplier(scope),
        )
        # Output aliases: an expression with bound parameters may render differently in GROUP BY.
        return stmt.where(
            InputTransaction.movement_type.in_(movement_types),
            not_reversed(tenant_id),
            InputTransaction.occurred_at >= low,
            InputTransaction.occurred_at < high,
            or_(*(and_(local >= start, local <= end) for start, end in windows)),
            *currency_predicate(currency, scope),
        ).group_by(InputTransaction.movement_type, literal_column("priced_currency"))

    def ledger_totals(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        ranges: tuple[tuple[date, date], ...],
    ) -> tuple[LedgerTotal, ...]:
        """Receipt, consumption, and waste money per range in one ledger pass. Ranges must not overlap."""
        local = _local_date(InputTransaction.occurred_at)
        which = case(*((and_(local >= start, local <= end), index) for index, (start, end) in enumerate(ranges)))
        stmt = self._priced_legs(
            (which.label("range_index"),),
            tenant_id=tenant_id,
            scope=scope,
            windows=ranges,
            movement_types=(MOVEMENT_TYPE_RECEIPT, MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_WASTE),
        ).group_by(literal_column("range_index"))
        return tuple(
            LedgerTotal(
                range_index=row.range_index,
                movement_type=row.movement_type,
                currency=row.priced_currency,
                amount=_dec(row.amount),
                movements=row.movements,
            )
            for row in self._session.execute(stmt).all()
        )

    def valued_by_receipt_date(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
    ) -> tuple[ValuedSlice, ...]:
        """Receipt, consumption, and waste amounts grouped by currency and receipt date."""
        lot_cost = _lot_cost(tenant_id)
        receipt = InputTransaction.movement_type == MOVEMENT_TYPE_RECEIPT
        amount = case(
            (receipt, InputTransaction.quantity * InputTransaction.unit_cost),
            else_=-InputTransaction.quantity * lot_cost.c.unit_cost,
        )
        currency = case((receipt, InputTransaction.currency), else_=lot_cost.c.currency)
        receipt_on = case(
            (receipt, cast(func.timezone(literal_column("'UTC'"), InputTransaction.occurred_at), Date)),
            else_=lot_cost.c.receipt_on,
        )
        low, high = _utc_bounds(start, end)
        local = _local_date(InputTransaction.occurred_at)
        stmt = self._join_legs(
            select(
                InputTransaction.movement_type.label("movement_type"),
                currency.label("priced_currency"),
                receipt_on.label("receipt_on"),
                func.coalesce(func.sum(amount), 0).label("amount"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            lot_cost=lot_cost,
            supplier=self._wants_supplier(scope),
        )
        stmt = stmt.where(
            InputTransaction.movement_type.in_((MOVEMENT_TYPE_RECEIPT, MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_WASTE)),
            not_reversed(tenant_id),
            InputTransaction.occurred_at >= low,
            InputTransaction.occurred_at < high,
            local >= start,
            local <= end,
            *currency_predicate(currency, scope),
        ).group_by(InputTransaction.movement_type, currency, receipt_on)
        slices: list[ValuedSlice] = []
        for row in self._session.execute(stmt).all():
            if row.receipt_on is None or row.priced_currency is None:
                slices.append(
                    ValuedSlice(
                        movement_type=row.movement_type,
                        currency=None,
                        receipt_on=start,
                        amount=_dec(row.amount),
                    )
                )
                continue
            slices.append(
                ValuedSlice(
                    movement_type=row.movement_type,
                    currency=row.priced_currency,
                    receipt_on=row.receipt_on,
                    amount=_dec(row.amount),
                )
            )
        return tuple(slices)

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
        bucket_column = _bucket(bucket, InputTransaction.occurred_at)
        stmt = self._priced_legs(
            (bucket_column.label("bucket_start"),),
            tenant_id=tenant_id,
            scope=scope,
            windows=((start, end),),
            movement_types=movement_types,
        ).group_by(bucket_column)
        found: dict[str, list[SeriesRow]] = {movement_type: [] for movement_type in movement_types}
        for row in self._session.execute(stmt).all():
            found[row.movement_type].append(
                SeriesRow(bucket_start=row.bucket_start, currency=row.priced_currency, amount=_dec(row.amount))
            )
        return {
            movement_type: tuple(sorted(rows, key=lambda point: (point.bucket_start, point.currency or "")))
            for movement_type, rows in found.items()
        }

    def stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        as_of: datetime,
    ) -> tuple[StockRow, ...]:
        """Stock per item, site, barn, and currency as of ``as_of``, valued at lot receipt cost."""
        balance = self._ensure_balances(tenant_id, as_of)
        lot_cost = _lot_cost(tenant_id)
        quantity = func.sum(balance.c.quantity)
        stmt = self._join_legs(
            select(
                *_place_columns(),
                lot_cost.c.currency.label("currency"),
                quantity.label("quantity"),
                func.coalesce(func.sum(balance.c.quantity * lot_cost.c.unit_cost), 0).label("value"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            lot_cost=lot_cost,
            supplier=self._wants_supplier(scope),
            source=balance,
        )
        stmt = stmt.where(*currency_predicate(lot_cost.c.currency, scope))
        stmt = stmt.group_by(*_place_columns(), lot_cost.c.currency).having(quantity != 0)
        return tuple(
            StockRow(place=_place(row), currency=row.currency, quantity=_dec(row.quantity), value=_dec(row.value))
            for row in self._session.execute(stmt).all()
        )

    def _lot_balances(self, *, tenant_id: UUID, scope: FactFilter, as_of: datetime) -> _Balances:
        """Every non-zero lot balance per place and currency, read once per request.

        Stock and expiry on the same Overview both need it, and it costs a pass over the ledger.
        """
        key = (tenant_id, scope, as_of)
        cached = self._balance_cache.get(key)
        if cached is not None:
            return cached
        lot_cost = _lot_cost(tenant_id)
        balance = self._ensure_balances(tenant_id, as_of)
        stmt = self._join_legs(
            select(
                InventoryLot.id,
                InventoryLot.lot_code,
                InventoryLot.expiry_date,
                InventoryItem.id,
                Site.id,
                Barn.id,
                ProductionStage.id,
                lot_cost.c.currency,
                balance.c.quantity,
                func.coalesce(balance.c.quantity * lot_cost.c.unit_cost, 0),
            ),
            tenant_id=tenant_id,
            scope=scope,
            lot_cost=lot_cost,
            supplier=self._wants_supplier(scope),
            lot_details=True,
            source=balance,
        )
        stmt = stmt.where(*currency_predicate(lot_cost.c.currency, scope))
        # One row per lot and bin with ids only, merged per place here: a wide GROUP BY sorts
        # every row, and carrying names on 20k rows costs more than looking them up once. The
        # connection runs it as plain Core, skipping ORM row loading (same transaction and RLS).
        names = self._place_names(tenant_id)
        places: dict[tuple[Any, ...], Place] = {}
        merged: dict[tuple[Any, ...], list[Any]] = {}  # (lot, place, currency) -> [lot row values]
        for (
            lot_id,
            lot_code,
            expiry_date,
            item_id,
            site_id,
            barn_id,
            stage_id,
            currency,
            held,
            value,
        ) in self._session.connection().execute(stmt).tuples().all():
            place_key = (item_id, barn_id, stage_id)
            place = places.get(place_key)
            if place is None:
                place = places[place_key] = names.place(item_id, site_id, barn_id, stage_id)
            merge_key = (lot_id, id(place), currency)
            found_row = merged.get(merge_key)
            if found_row is None:
                merged[merge_key] = [lot_id, lot_code, place, expiry_date, currency, _dec(held), _dec(value)]
            else:  # the same lot in two bins of one barn
                found_row[5] += _dec(held)
                found_row[6] += _dec(value)
        lots: list[LotRow] = []
        unlotted: list[_Unlotted] = []
        for lot_id, lot_code, place, expiry_date, currency, held, value in merged.values():
            if held == 0:
                continue
            if lot_id is None:
                unlotted.append(_Unlotted(place, currency, held, value))
            else:
                lots.append(LotRow(lot_id, lot_code, place, expiry_date, currency, held, value))
        found = _Balances(lots=tuple(lots), unlotted=tuple(unlotted))
        self._balance_cache[key] = found
        return found

    def _place_names(self, tenant_id: UUID) -> _PlaceNames:
        """Codes and names of the tenant's items, sites, barns, and stages, read once per request."""
        cached = self._names_cache.get(tenant_id)
        if cached is not None:
            return cached

        def rows(*columns: Any) -> dict[Any, tuple[Any, ...]]:
            table = columns[0].class_
            stmt = select(*columns).where(table.tenant_id == tenant_id)
            return {row[0]: tuple(row[1:]) for row in self._session.execute(stmt).tuples()}

        found = _PlaceNames(
            items=rows(
                InventoryItem.id,
                InventoryItem.code,
                InventoryItem.name,
                InventoryItem.item_class,
                InventoryItem.base_uom,
            ),
            sites=rows(Site.id, Site.code, Site.name),
            barns=rows(Barn.id, Barn.code, Barn.name),
            stages=rows(ProductionStage.id, ProductionStage.code, ProductionStage.name),
        )
        self._names_cache[tenant_id] = found
        return found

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
        low, high = _utc_bounds(start, end)
        stmt = self._join_legs(
            select(*_place_columns(), func.sum(func.abs(InputTransaction.quantity)).label("quantity")),
            tenant_id=tenant_id,
            scope=scope,
            supplier=self._wants_supplier(scope),
        )
        stmt = stmt.where(
            InputTransaction.movement_type == movement_type,
            not_reversed(tenant_id),
            InputTransaction.occurred_at >= low,
            InputTransaction.occurred_at < high,
            _local_date(InputTransaction.occurred_at) >= start,
            _local_date(InputTransaction.occurred_at) <= end,
        ).group_by(*_place_columns())
        return tuple(
            QuantityRow(place=_place(row), quantity=_dec(row.quantity)) for row in self._session.execute(stmt).all()
        )

    def stock_policies(self, *, tenant_id: UUID, scope: FactFilter) -> tuple[PolicyRow, ...]:
        """Active stock policies per item, site, and barn.

        A policy has no supplier; a supplier filter matches the item's catalog supplier.
        """
        stmt = (
            select(
                *_place_columns(),
                func.sum(StockPolicy.average_daily_demand).label("demand"),
                func.max(StockPolicy.lead_time_days).label("lead_time"),
                func.sum(StockPolicy.safety_stock).label("safety"),
            )
            .select_from(StockPolicy)
            .join(Bin, and_(Bin.tenant_id == StockPolicy.tenant_id, Bin.id == StockPolicy.bin_id))
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
            .join(
                InventoryItem,
                and_(InventoryItem.tenant_id == StockPolicy.tenant_id, InventoryItem.id == StockPolicy.item_id),
            )
        )
        stmt = _with_stage(stmt, StockPolicy.tenant_id).where(
            StockPolicy.tenant_id == tenant_id, StockPolicy.is_active.is_(True), *place_predicates(scope)
        )
        if scope.supplier_ids is not None:
            stmt = stmt.where(InventoryItem.supplier_id.in_(scope.supplier_ids))
        stmt = stmt.group_by(*_place_columns())
        return tuple(
            PolicyRow(
                place=_place(row),
                average_daily_demand=_dec(row.demand),
                lead_time_days=_dec(row.lead_time),
                safety_stock=_dec(row.safety),
            )
            for row in self._session.execute(stmt).all()
        )

    def expiry_rollups(  # pylint: disable=too-many-arguments,too-many-locals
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
        """Bucket counts for one shared boundary list, and the first ``limit`` lots to act on.

        Counts are per lot, place, and currency, which is the grain the lot list uses, so a lot
        stored in two barns counts twice and a lot in two bins of one barn counts once.
        Dated feed lots are left out of the buckets when ``include_feed`` is false. Lots with
        no expiry date are always counted.
        """
        balance = self._ensure_balances(tenant_id, as_of)
        lot_cost = _lot_cost(tenant_id)
        quantity = func.sum(balance.c.quantity)
        stage = _stage(with_nodes=True)
        boundaries = tuple(sorted(boundaries))
        per_place = self._join_legs(
            select(
                InventoryLot.expiry_date.label("expiry_date"),
                InventoryItem.item_class.label("item_class"),
                lot_cost.c.currency.label("currency"),
                quantity.label("quantity"),
                func.coalesce(func.sum(balance.c.quantity * lot_cost.c.unit_cost), 0).label("value"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            lot_cost=lot_cost,
            supplier=self._wants_supplier(scope),
            lots=True,
            source=balance,
        )
        per_place = (
            per_place.where(*currency_predicate(lot_cost.c.currency, scope))
            .group_by(
                InventoryLot.id,
                InventoryLot.expiry_date,
                InventoryItem.id,
                InventoryItem.item_class,
                Barn.id,
                stage,
                lot_cost.c.currency,
            )
            .having(quantity > 0)
            .subquery("per_place")
        )
        expiry = per_place.c.expiry_date
        dated_feed = and_(expiry.is_not(None), per_place.c.item_class == ITEM_CLASS_FEED_INGREDIENT)
        bucket_whens: list[tuple[Any, int | None]] = [(expiry.is_(None), -2)]
        if not include_feed:
            bucket_whens.append((dated_feed, None))
        bucket_whens.append((expiry < today, -1))
        bucket_whens.extend((expiry <= today + timedelta(days=day), day) for day in boundaries)
        bucket = case(*bucket_whens)
        totals = self._session.execute(
            select(
                bucket.label("bucket"),
                per_place.c.currency,
                func.count().label("lots"),
                func.coalesce(func.sum(per_place.c.value), 0).label("value"),
            ).group_by(bucket, per_place.c.currency)
        ).all()
        # The overview only needs the bucket totals. Building the lot list is a second join of every balance.
        if limit <= 0:
            return (
                tuple(
                    ExpiryRollup(bucket=row.bucket, currency=row.currency, lots=row.lots, value=_dec(row.value))
                    for row in totals
                ),
                (),
            )
        horizon = today + timedelta(days=boundaries[-1]) if boundaries else today - timedelta(days=1)
        listed_cost = _lot_cost(tenant_id)
        listed_quantity = func.sum(balance.c.quantity)
        listed = self._join_legs(
            select(
                InventoryLot.id.label("lot_id"),
                InventoryLot.lot_code.label("lot_code"),
                InventoryLot.expiry_date.label("expiry_date"),
                *_place_columns(),
                listed_cost.c.currency.label("currency"),
                listed_quantity.label("quantity"),
                func.coalesce(func.sum(balance.c.quantity * listed_cost.c.unit_cost), 0).label("value"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            lot_cost=listed_cost,
            supplier=self._wants_supplier(scope),
            lots=True,
            source=balance,
        )
        not_yet_expired = (InventoryLot.expiry_date >= today,) if expiring_only else ()
        dated_feed_out = () if include_feed else (InventoryItem.item_class != ITEM_CLASS_FEED_INGREDIENT,)
        listed = (
            listed.where(
                InventoryLot.expiry_date.is_not(None),
                InventoryLot.expiry_date <= horizon,
                *not_yet_expired,
                *dated_feed_out,
                *currency_predicate(listed_cost.c.currency, scope),
            )
            .group_by(
                InventoryLot.id,
                InventoryLot.lot_code,
                InventoryLot.expiry_date,
                *_place_columns(),
                listed_cost.c.currency,
            )
            .having(listed_quantity > 0)
            .order_by(InventoryLot.expiry_date, InventoryItem.code, InventoryLot.lot_code)
            .limit(limit)
        )
        return (
            tuple(
                ExpiryRollup(bucket=row.bucket, currency=row.currency, lots=row.lots, value=_dec(row.value))
                for row in totals
            ),
            tuple(
                LotRow(
                    lot_id=row.lot_id,
                    lot_code=row.lot_code,
                    place=_place(row),
                    expiry_date=row.expiry_date,
                    currency=row.currency,
                    quantity=_dec(row.quantity),
                    value=_dec(row.value),
                )
                for row in self._session.execute(listed).all()
            ),
        )

    def lots_on_hand(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        as_of: datetime,
    ) -> tuple[LotRow, ...]:
        """Lots with stock remaining, valued at their receipt cost."""
        balances = self._lot_balances(tenant_id=tenant_id, scope=scope, as_of=as_of)
        return tuple(lot for lot in balances.lots if lot.quantity > 0)

    # ------------------------------------------------------------------ purchase orders

    @staticmethod
    def _join_orders(stmt: Any, *, tenant_id: UUID, scope: FactFilter, receipts: bool) -> Any:
        """Join a PO line (and optionally its receipts) to site, item, and supplier, then filter.

        Purchase orders are site-grain: a barn filter is ignored here, and the response says so.
        """
        base = PurchaseOrderLineReceipt if receipts else PurchaseOrderLine
        stmt = stmt.select_from(base)
        if receipts:
            stmt = stmt.join(
                PurchaseOrderLine,
                and_(
                    PurchaseOrderLine.tenant_id == PurchaseOrderLineReceipt.tenant_id,
                    PurchaseOrderLine.id == PurchaseOrderLineReceipt.purchase_order_line_id,
                ),
            )
        stmt = (
            stmt.join(
                PurchaseOrder,
                and_(
                    PurchaseOrder.tenant_id == PurchaseOrderLine.tenant_id,
                    PurchaseOrder.id == PurchaseOrderLine.purchase_order_id,
                ),
            )
            .join(
                Site,
                and_(Site.tenant_id == PurchaseOrder.tenant_id, Site.id == PurchaseOrder.destination_site_id),
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == PurchaseOrderLine.tenant_id,
                    InventoryItem.id == PurchaseOrderLine.item_id,
                ),
            )
            .join(
                Supplier,
                and_(Supplier.tenant_id == PurchaseOrder.tenant_id, Supplier.id == PurchaseOrder.supplier_id),
            )
            .where(PurchaseOrderLine.tenant_id == tenant_id)
        )
        if scope.site_ids is not None:
            stmt = stmt.where(Site.id.in_(scope.site_ids))
        if scope.item_ids is not None:
            stmt = stmt.where(InventoryItem.id.in_(scope.item_ids))
        if scope.item_classes is not None:
            stmt = stmt.where(InventoryItem.item_class.in_(scope.item_classes))
        if scope.reference_product_ids is not None:
            stmt = stmt.where(InventoryItem.reference_product_id.in_(scope.reference_product_ids))
        if scope.supplier_ids is not None:
            stmt = stmt.where(Supplier.id.in_(scope.supplier_ids))
        if scope.stage_ids is not None:
            stmt = stmt.where(_stage(with_nodes=False).in_(scope.stage_ids))
        priced = PurchaseOrderLineReceipt.currency if receipts else PurchaseOrderLine.currency
        return stmt.where(*currency_predicate(priced, scope))

    def committed_spend(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        group_by: str,
        bucket: str | None = None,
    ) -> SpendResult:
        """Confirmed, non-cancelled purchase-order lines by purchase (invoice) date. Site grain only."""
        columns = _group_columns(group_by, legs=False)
        amount = func.coalesce(func.sum(PurchaseOrderLine.qty_ordered * PurchaseOrderLine.unit_cost), 0)
        purchase_day = _purchase_day()

        def build(group: tuple[ColumnElement[Any], ...]) -> Any:
            stmt = self._join_orders(
                select(*_labelled(group), PurchaseOrderLine.currency.label("currency"), amount.label("amount")),
                tenant_id=tenant_id,
                scope=scope,
                receipts=False,
            )
            return stmt.where(
                PurchaseOrder.confirmed_at.is_not(None),
                PurchaseOrder.cancelled_at.is_(None),
                PurchaseOrderLine.cancelled_at.is_(None),
                # Invoice day (fallback: confirmation day) — do not gate on load/confirm UTC,
                # or backdated invoices fall out of the selected horizon.
                purchase_day >= start,
                purchase_day <= end,
            )

        quantity = func.sum(PurchaseOrderLine.qty_ordered) if group_by == "item" else literal_column("NULL::numeric")
        stmt = (
            build(columns)
            .add_columns(quantity.label("quantity"), func.count().label("movements"))
            .group_by(*columns, PurchaseOrderLine.currency)
        )
        rows = tuple(
            MoneyRow(
                group=_group_of(row, group_by),
                currency=row.currency,
                amount=_dec(row.amount),
                quantity=None if row.quantity is None else _dec(row.quantity),
                movements=row.movements,
            )
            for row in self._session.execute(stmt).all()
        )
        series: tuple[SeriesRow, ...] = ()
        if bucket is not None:
            bucket_column = _day_bucket(bucket, purchase_day)
            series_stmt = (
                build(())
                .add_columns(bucket_column.label("bucket_start"))
                .group_by(bucket_column, PurchaseOrderLine.currency)
            )
            series = tuple(
                sorted(
                    (
                        SeriesRow(bucket_start=row.bucket_start, currency=row.currency, amount=_dec(row.amount))
                        for row in self._session.execute(series_stmt).all()
                    ),
                    key=lambda point: (point.bucket_start, point.currency or ""),
                )
            )
        return SpendResult(rows=rows, series=series)

    def monthly_purchases(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
    ) -> tuple[MonthlyPurchaseRow, ...]:
        """Confirmed, non-cancelled purchase-order lines per product, calendar month, and currency."""
        # The purchase date is the supplier invoice day; the approval day stands in only when none was recorded.
        day = _purchase_day()
        month = cast(func.date_trunc(literal_column("'month'"), day), Date)
        stmt = (
            self._join_orders(
                select(
                    InventoryItem.id.label("item_id"),
                    InventoryItem.code.label("item_code"),
                    InventoryItem.name.label("item_name"),
                    InventoryItem.item_class.label("item_class"),
                    PurchaseOrderLine.qty_uom.label("quantity_uom"),
                    month.label("month_start"),
                    PurchaseOrderLine.currency.label("currency"),
                    func.count().label("lines"),
                    func.coalesce(func.sum(PurchaseOrderLine.qty_ordered), 0).label("quantity"),
                    func.coalesce(func.sum(PurchaseOrderLine.qty_ordered * PurchaseOrderLine.unit_cost), 0).label(
                        "amount"
                    ),
                ),
                tenant_id=tenant_id,
                scope=scope,
                receipts=False,
            )
            .where(
                PurchaseOrder.confirmed_at.is_not(None),
                PurchaseOrder.cancelled_at.is_(None),
                PurchaseOrderLine.cancelled_at.is_(None),
                day >= start,
                day <= end,
            )
            .group_by(
                InventoryItem.id,
                InventoryItem.code,
                InventoryItem.name,
                InventoryItem.item_class,
                PurchaseOrderLine.qty_uom,
                month,
                PurchaseOrderLine.currency,
            )
        )
        return tuple(
            MonthlyPurchaseRow(
                item_id=row.item_id,
                item_code=row.item_code,
                item_name=row.item_name,
                item_class=row.item_class,
                quantity_uom=row.quantity_uom,
                month_start=row.month_start,
                currency=row.currency,
                lines=int(row.lines),
                quantity=_dec(row.quantity),
                amount=_dec(row.amount),
            )
            for row in self._session.execute(stmt).all()
        )

    def catalog_items(self, *, tenant_id: UUID, scope: FactFilter) -> tuple[CatalogItemRow, ...]:
        """Every active registered product that the item filters of ``scope`` allow."""
        stmt = select(
            InventoryItem.id,
            InventoryItem.code,
            InventoryItem.name,
            InventoryItem.item_class,
            InventoryItem.base_uom,
        ).where(
            InventoryItem.tenant_id == tenant_id,
            InventoryItem.is_active.is_(True),
            InventoryItem.deleted_at.is_(None),
        )
        if scope.item_ids is not None:
            stmt = stmt.where(InventoryItem.id.in_(scope.item_ids))
        if scope.item_classes is not None:
            stmt = stmt.where(InventoryItem.item_class.in_(scope.item_classes))
        if scope.reference_product_ids is not None:
            stmt = stmt.where(InventoryItem.reference_product_id.in_(scope.reference_product_ids))
        return tuple(
            CatalogItemRow(item_id=row[0], item_code=row[1], item_name=row[2], item_class=row[3], base_uom=row[4])
            for row in self._session.execute(stmt.order_by(InventoryItem.code)).all()
        )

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
        columns = _group_columns(group_by, legs=False)
        low, high = _utc_bounds(start, end)
        receipt = PurchaseOrderLineReceipt
        stmt = self._join_orders(
            select(
                *_labelled(columns),
                receipt.currency.label("currency"),
                func.sum((receipt.unit_cost - PurchaseOrderLine.unit_cost) * receipt.quantity).label("variance"),
                func.sum(receipt.quantity * receipt.unit_cost).label("received_amount"),
                func.count().label("receipts"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            receipts=True,
        )
        stmt = stmt.where(
            receipt.currency == PurchaseOrderLine.currency,
            receipt.received_at >= low,
            receipt.received_at < high,
            _local_date(receipt.received_at) >= start,
            _local_date(receipt.received_at) <= end,
        ).group_by(*columns, receipt.currency)
        return tuple(
            VarianceRow(
                group=_group_of(row, group_by),
                currency=row.currency,
                variance=_dec(row.variance),
                received_amount=_dec(row.received_amount),
                receipts=row.receipts,
            )
            for row in self._session.execute(stmt).all()
        )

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
        low, high = _utc_bounds(start, end)
        receipt = PurchaseOrderLineReceipt
        bucket_column = _bucket(bucket, receipt.received_at)
        supplier_key, supplier_code, supplier_name = _supplier_group()
        quantity = func.sum(receipt.quantity)
        stmt = self._join_orders(
            select(
                InventoryItem.id.label("item_id"),
                InventoryItem.code.label("item_code"),
                InventoryItem.name.label("item_name"),
                InventoryItem.base_uom.label("quantity_uom"),
                supplier_key.label("supplier_key"),
                supplier_code.label("supplier_code"),
                supplier_name.label("supplier_name"),
                bucket_column.label("bucket_start"),
                receipt.currency.label("currency"),
                (func.sum(receipt.quantity * receipt.unit_cost) / func.nullif(quantity, 0)).label("average_cost"),
                quantity.label("quantity"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            receipts=True,
        )
        stmt = stmt.where(
            receipt.received_at >= low,
            receipt.received_at < high,
            _local_date(receipt.received_at) >= start,
            _local_date(receipt.received_at) <= end,
        ).group_by(
            InventoryItem.id,
            InventoryItem.code,
            InventoryItem.name,
            InventoryItem.base_uom,
            supplier_key,
            supplier_code,
            supplier_name,
            bucket_column,
            receipt.currency,
        )
        rows: dict[tuple[Any, ...], PriceRow] = {}
        for row in self._session.execute(stmt).all():
            if row.average_cost is None:
                continue
            key = (row.item_id, row.supplier_key, row.bucket_start, row.currency)
            rows[key] = PriceRow(
                item_id=row.item_id,
                item_code=row.item_code,
                item_name=row.item_name,
                quantity_uom=row.quantity_uom,
                supplier=Group(key=row.supplier_key, code=row.supplier_code, name=row.supplier_name),
                bucket_start=row.bucket_start,
                currency=row.currency,
                average_cost=_dec(row.average_cost),
                quantity=_dec(row.quantity),
            )
        grouped: dict[Any, list[PriceRow]] = defaultdict(list)
        for price in rows.values():
            grouped[(price.item_code, price.supplier.code, price.currency)].append(price)
        return tuple(point for key in sorted(grouped) for point in sorted(grouped[key], key=lambda p: p.bucket_start))

    def purchase_line_facts(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        start: date,
        end: date,
        as_of: datetime,
    ) -> tuple[PurchaseLineFact, ...]:
        """Purchase-order lines confirmed, received, or used in the window, with lot-level use.

        Consumption and waste are legs on lots this line created. On-hand is the signed
        sum of those lots up to ``as_of``. Expiring quantity is the part of that balance
        whose lot date is already past or within 30 days.
        """
        low, high = _utc_bounds(start, end)
        horizon = as_of.date() + timedelta(days=30)

        def in_window(stamp: Any) -> ColumnElement[bool]:
            return and_(stamp >= low, stamp < high, _local_date(stamp) >= start, _local_date(stamp) <= end)

        purchase_day = _purchase_day()
        touched = or_(
            and_(
                PurchaseOrder.confirmed_at.is_not(None),
                purchase_day >= start,
                purchase_day <= end,
            ),
            exists(
                select(PurchaseOrderLineReceipt.id).where(
                    PurchaseOrderLineReceipt.tenant_id == PurchaseOrderLine.tenant_id,
                    PurchaseOrderLineReceipt.purchase_order_line_id == PurchaseOrderLine.id,
                    in_window(PurchaseOrderLineReceipt.received_at),
                )
            ),
            exists(
                select(InputTransaction.id)
                .join(
                    InventoryLot,
                    and_(
                        InventoryLot.tenant_id == InputTransaction.tenant_id,
                        InventoryLot.id == InputTransaction.lot_id,
                    ),
                )
                .where(
                    InventoryLot.tenant_id == PurchaseOrderLine.tenant_id,
                    InventoryLot.purchase_order_line_id == PurchaseOrderLine.id,
                    InputTransaction.movement_type.in_((MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_WASTE)),
                    not_reversed(tenant_id),
                    in_window(InputTransaction.occurred_at),
                )
            ),
        )
        lines = self._join_orders(
            select(
                PurchaseOrderLine.id.label("line_id"),
                PurchaseOrder.id.label("purchase_order_id"),
                PurchaseOrder.po_number.label("po_number"),
                PurchaseOrderLine.line_number.label("line_number"),
                InventoryItem.id.label("item_id"),
                InventoryItem.code.label("item_code"),
                InventoryItem.name.label("item_name"),
                PurchaseOrderLine.qty_uom.label("quantity_uom"),
                Site.id.label("site_id"),
                Site.code.label("site_code"),
                Supplier.id.label("supplier_id"),
                Supplier.code.label("supplier_code"),
                Supplier.name.label("supplier_name"),
                PurchaseOrderLine.qty_ordered.label("ordered_qty"),
                PurchaseOrderLine.unit_cost.label("ordered_unit_cost"),
                PurchaseOrderLine.currency.label("currency"),
            ),
            tenant_id=tenant_id,
            scope=scope,
            receipts=False,
        ).where(
            PurchaseOrder.cancelled_at.is_(None),
            PurchaseOrderLine.cancelled_at.is_(None),
            touched,
        )
        found = list(self._session.execute(lines).all())
        if not found:
            return ()
        ids = [row.line_id for row in found]
        received = {
            row.line_id: row
            for row in self._session.execute(
                select(
                    PurchaseOrderLineReceipt.purchase_order_line_id.label("line_id"),
                    func.sum(PurchaseOrderLineReceipt.quantity).label("qty"),
                    (
                        func.sum(PurchaseOrderLineReceipt.quantity * PurchaseOrderLineReceipt.unit_cost)
                        / func.nullif(func.sum(PurchaseOrderLineReceipt.quantity), 0)
                    ).label("unit_cost"),
                )
                .where(
                    PurchaseOrderLineReceipt.tenant_id == tenant_id,
                    PurchaseOrderLineReceipt.purchase_order_line_id.in_(ids),
                    PurchaseOrderLineReceipt.received_at >= low,
                    PurchaseOrderLineReceipt.received_at < high,
                )
                .group_by(PurchaseOrderLineReceipt.purchase_order_line_id)
            ).all()
        }
        used = {
            row.line_id: row
            for row in self._session.execute(
                select(
                    InventoryLot.purchase_order_line_id.label("line_id"),
                    func.sum(
                        case(
                            (
                                InputTransaction.movement_type == MOVEMENT_TYPE_CONSUMPTION,
                                func.abs(InputTransaction.quantity),
                            ),
                            else_=0,
                        )
                    ).label("consumed"),
                    func.sum(
                        case(
                            (
                                InputTransaction.movement_type == MOVEMENT_TYPE_WASTE,
                                func.abs(InputTransaction.quantity),
                            ),
                            else_=0,
                        )
                    ).label("wasted"),
                )
                .join(
                    InventoryLot,
                    and_(
                        InventoryLot.tenant_id == InputTransaction.tenant_id,
                        InventoryLot.id == InputTransaction.lot_id,
                    ),
                )
                .where(
                    InputTransaction.tenant_id == tenant_id,
                    InventoryLot.purchase_order_line_id.in_(ids),
                    InputTransaction.movement_type.in_((MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_WASTE)),
                    not_reversed(tenant_id),
                    InputTransaction.occurred_at >= low,
                    InputTransaction.occurred_at < high,
                )
                .group_by(InventoryLot.purchase_order_line_id)
            ).all()
        }
        held = {
            row.line_id: row
            for row in self._session.execute(
                select(
                    InventoryLot.purchase_order_line_id.label("line_id"),
                    func.sum(InputTransaction.quantity).label("on_hand"),
                    func.sum(
                        case(
                            (
                                and_(
                                    InventoryLot.expiry_date.is_not(None),
                                    InventoryLot.expiry_date <= horizon,
                                ),
                                InputTransaction.quantity,
                            ),
                            else_=0,
                        )
                    ).label("expiring"),
                )
                .join(
                    InventoryLot,
                    and_(
                        InventoryLot.tenant_id == InputTransaction.tenant_id,
                        InventoryLot.id == InputTransaction.lot_id,
                    ),
                )
                .where(
                    InputTransaction.tenant_id == tenant_id,
                    InventoryLot.purchase_order_line_id.in_(ids),
                    InputTransaction.occurred_at <= as_of,
                )
                .group_by(InventoryLot.purchase_order_line_id)
            ).all()
        }
        legs = {
            row.line_id: row
            for row in self._session.execute(
                select(
                    InventoryLot.purchase_order_line_id.label("line_id"),
                    func.sum(
                        case(
                            (InputTransaction.movement_type == MOVEMENT_TYPE_RECEIPT, InputTransaction.quantity),
                            else_=0,
                        )
                    ).label("received_to_date"),
                    func.sum(
                        case(
                            (
                                InputTransaction.movement_type == MOVEMENT_TYPE_CONSUMPTION,
                                func.abs(InputTransaction.quantity),
                            ),
                            else_=0,
                        )
                    ).label("consumed_to_date"),
                    *(
                        func.count(
                            case(
                                (
                                    and_(
                                        InputTransaction.movement_type == kind,
                                        InputTransaction.occurred_at >= low,
                                        InputTransaction.occurred_at < high,
                                    ),
                                    1,
                                )
                            )
                        ).label(label)
                        for kind, label in (
                            (MOVEMENT_TYPE_RECEIPT, "receipt_moves"),
                            (MOVEMENT_TYPE_CONSUMPTION, "consumption_moves"),
                            (MOVEMENT_TYPE_WASTE, "waste_moves"),
                        )
                    ),
                )
                .join(
                    InventoryLot,
                    and_(
                        InventoryLot.tenant_id == InputTransaction.tenant_id,
                        InventoryLot.id == InputTransaction.lot_id,
                    ),
                )
                .where(
                    InputTransaction.tenant_id == tenant_id,
                    InventoryLot.purchase_order_line_id.in_(ids),
                    InputTransaction.movement_type.in_(
                        (MOVEMENT_TYPE_RECEIPT, MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_WASTE)
                    ),
                    not_reversed(tenant_id),
                    InputTransaction.occurred_at <= as_of,
                )
                .group_by(InventoryLot.purchase_order_line_id)
            ).all()
        }
        facts: list[PurchaseLineFact] = []
        for row in found:
            receipt = received.get(row.line_id)
            leg = legs.get(row.line_id)
            use = used.get(row.line_id)
            stock = held.get(row.line_id)
            facts.append(
                PurchaseLineFact(
                    line_id=row.line_id,
                    purchase_order_id=row.purchase_order_id,
                    po_number=row.po_number,
                    line_number=row.line_number,
                    item_id=row.item_id,
                    item_code=row.item_code,
                    item_name=row.item_name,
                    quantity_uom=row.quantity_uom,
                    site_id=row.site_id,
                    site_code=row.site_code,
                    supplier_id=row.supplier_id,
                    supplier_code=row.supplier_code,
                    supplier_name=row.supplier_name,
                    ordered_qty=_dec(row.ordered_qty),
                    ordered_unit_cost=_dec(row.ordered_unit_cost),
                    currency=row.currency,
                    received_qty=_dec(receipt.qty) if receipt is not None else _ZERO,
                    received_unit_cost=(
                        _dec(receipt.unit_cost) if receipt is not None and receipt.unit_cost is not None else None
                    ),
                    consumed_qty=_dec(use.consumed) if use is not None else _ZERO,
                    wasted_qty=_dec(use.wasted) if use is not None else _ZERO,
                    on_hand_qty=_dec(stock.on_hand) if stock is not None else _ZERO,
                    expiring_qty=_dec(stock.expiring) if stock is not None else _ZERO,
                    receipt_movements=int(leg.receipt_moves) if leg is not None else 0,
                    consumption_movements=int(leg.consumption_moves) if leg is not None else 0,
                    waste_movements=int(leg.waste_moves) if leg is not None else 0,
                    received_to_date_qty=_dec(leg.received_to_date) if leg is not None else _ZERO,
                    consumed_to_date_qty=_dec(leg.consumed_to_date) if leg is not None else _ZERO,
                )
            )
        facts.sort(key=lambda fact: (fact.po_number, fact.line_number))
        return tuple(facts)
