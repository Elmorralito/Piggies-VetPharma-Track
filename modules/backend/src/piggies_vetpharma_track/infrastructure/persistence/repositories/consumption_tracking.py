"""SQLAlchemy adapter: ordered/received/consumed totals bucketed by site-local period."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, TypeVarTuple
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Date,
    DateTime,
    Select,
    and_,
    case,
    cast,
    exists,
    func,
    literal_column,
    or_,
    select,
)
from sqlalchemy.orm import InstrumentedAttribute, Session, aliased

from piggies_vetpharma_track.application.ports.consumption_tracking import (
    GRAIN_BARN,
    GRAIN_SITE,
    TrackingPeriodTotal,
    TrackingScope,
)
from piggies_vetpharma_track.domain.consumption_tracking import TRACKING_GRANULARITIES
from piggies_vetpharma_track.domain.consumption_tracking.units import line_to_base_factor
from piggies_vetpharma_track.domain.insights import FactFilter
from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
    MOVEMENT_TYPE_TRANSFER_IN,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    FeedIngredient,
    InventoryItem,
    UomConversion,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import PurchaseOrder, PurchaseOrderLine
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
    ReplenishmentRequest,
    StockPolicy,
)
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import (
    item_predicates,
    lot_supplier_in,
    not_reversed,
    place_predicates,
    tune_read_transaction,
)

_DIRECT_MOVEMENT_TYPES = (MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_RECEIPT)
_ZERO = Decimal(0)
# SQLAlchemy 2.1 parameterizes Select by each column, so Select[Any] rejects a multi-column select.
_SelectCols = TypeVarTuple("_SelectCols")

_SITE_COLUMNS: dict[str, Any] = {
    "item_id": InventoryItem.id,
    "item_code": InventoryItem.code,
    "item_name": InventoryItem.name,
    "item_class": InventoryItem.item_class,
    "quantity_uom": InventoryItem.base_uom,
    "site_id": Site.id,
    "site_code": Site.code,
    "site_name": Site.name,
    "site_timezone": Site.timezone,
}
_BARN_COLUMNS: dict[str, Any] = {
    **_SITE_COLUMNS,
    "barn_id": Barn.id,
    "barn_code": Barn.code,
    "barn_name": Barn.name,
}

_PeriodKey = tuple[UUID, UUID, date]


def _columns(grain: str) -> dict[str, Any]:
    if grain not in (GRAIN_SITE, GRAIN_BARN):
        raise ValueError(f"unknown tracking grain: {grain}")
    return _BARN_COLUMNS if grain == GRAIN_BARN else _SITE_COLUMNS


def _place_id(grain: str) -> Any:
    return Barn.id if grain == GRAIN_BARN else Site.id


def _site_local(timestamp: InstrumentedAttribute[Any] | ColumnElement[Any]) -> ColumnElement[Any]:
    return func.timezone(Site.timezone, timestamp)


def _period_bucket(granularity: str, timestamp: InstrumentedAttribute[Any]) -> ColumnElement[Any]:
    if granularity not in TRACKING_GRANULARITIES and granularity != "day":
        raise ValueError(f"unknown tracking granularity: {granularity}")
    # Validated literal: a bound parameter would render differently in SELECT and GROUP BY.
    return cast(func.date_trunc(literal_column(f"'{granularity}'"), _site_local(timestamp)), Date)


def _order_day() -> ColumnElement[Any]:
    """Supplier invoice day. The approval day is used only when the order has no invoice date."""
    approved = cast(_site_local(PurchaseOrder.confirmed_at), Date)
    return func.coalesce(PurchaseOrder.invoice_date, approved)


def _day_bucket(granularity: str, day: ColumnElement[Any]) -> ColumnElement[Any]:
    if granularity not in TRACKING_GRANULARITIES and granularity != "day":
        raise ValueError(f"unknown tracking granularity: {granularity}")
    return cast(
        func.date_trunc(literal_column(f"'{granularity}'"), cast(day, DateTime(timezone=False))),
        Date,
    )


def _inbound_from_elsewhere(grain: str) -> ColumnElement[bool]:
    """Transfer-in legs from another place: another site, or at barn grain another barn.

    A move inside the place is not a receipt.
    """
    source_bin, source_pen, source_barn = aliased(Bin), aliased(Pen), aliased(Barn)
    elsewhere = source_barn.id != Barn.id if grain == GRAIN_BARN else source_barn.site_id != Site.id
    return and_(
        InputTransaction.movement_type == MOVEMENT_TYPE_TRANSFER_IN,
        exists(
            select(StockTransfer.id)
            .join(
                source_bin,
                and_(source_bin.tenant_id == StockTransfer.tenant_id, source_bin.id == StockTransfer.source_bin_id),
            )
            .join(source_pen, and_(source_pen.tenant_id == source_bin.tenant_id, source_pen.id == source_bin.pen_id))
            .join(
                source_barn,
                and_(source_barn.tenant_id == source_pen.tenant_id, source_barn.id == source_pen.barn_id),
            )
            .where(
                StockTransfer.tenant_id == InputTransaction.tenant_id,
                StockTransfer.inbound_transaction_id == InputTransaction.id,
                elsewhere,
            )
        ),
    )


def _movement_total(
    movement_type: str, quantity: ColumnElement[Any] | InstrumentedAttribute[Any]
) -> ColumnElement[Any]:
    return func.coalesce(
        func.sum(case((InputTransaction.movement_type == movement_type, quantity), else_=0)),
        0,
    )


def _scope_of(row: Any) -> TrackingScope:
    mapping = row._mapping  # pylint: disable=protected-access
    return TrackingScope(
        item_id=row.item_id,
        item_code=row.item_code,
        item_name=row.item_name,
        item_class=row.item_class,
        quantity_uom=row.quantity_uom,
        site_id=row.site_id,
        site_code=row.site_code,
        site_name=row.site_name,
        site_timezone=row.site_timezone,
        barn_id=mapping.get("barn_id"),
        barn_code=mapping.get("barn_code"),
        barn_name=mapping.get("barn_name"),
    )


def _decimal(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _empty_total(row: Any) -> TrackingPeriodTotal:
    return TrackingPeriodTotal(
        scope=_scope_of(row),
        period_start=row.period_start,
        ordered=_ZERO,
        consumed=_ZERO,
        received_from_suppliers=_ZERO,
        received_from_transfers=_ZERO,
    )


def _item_conversions(
    by_item: dict[UUID | None, dict[tuple[str, str], Decimal]], item_id: UUID
) -> dict[tuple[str, str], Decimal]:
    """Tenant-wide conversions overlaid by the item's own, as receiving resolves them."""
    return {**by_item.get(None, {}), **by_item.get(item_id, {})}


def _join_places[*Cols](stmt: Select[*Cols], *, tenant: Any, bin_id: Any, item_id: Any) -> Select[*Cols]:
    """Join a bin up to its site, and the item."""
    return (
        stmt.join(Bin, and_(Bin.tenant_id == tenant, Bin.id == bin_id))
        .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
        .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
        .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
        .join(InventoryItem, and_(InventoryItem.tenant_id == tenant, InventoryItem.id == item_id))
    )


class SqlAlchemyConsumptionTrackingQuery:
    """Ledger movements joined up the bin → site hierarchy, plus confirmed PO lines by destination site."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._activity_cache: dict[
            tuple[UUID, FactFilter, str, datetime], dict[tuple[UUID, UUID], tuple[date | None, Decimal]]
        ] = {}
        tune_read_transaction(session)

    @staticmethod
    def _ledger_scoped(
        stmt: Select[*_SelectCols],
        *,
        tenant_id: UUID,
        scope: FactFilter,
        grain: str,
        transfers_only: bool = False,
    ) -> Select[*_SelectCols]:
        inbound = _inbound_from_elsewhere(grain)
        stmt = _join_places(
            stmt.select_from(InputTransaction),
            tenant=InputTransaction.tenant_id,
            bin_id=InputTransaction.bin_id,
            item_id=InputTransaction.item_id,
        ).where(
            InputTransaction.tenant_id == tenant_id,
            inbound if transfers_only else or_(InputTransaction.movement_type.in_(_DIRECT_MOVEMENT_TYPES), inbound),
            not_reversed(tenant_id),
            *place_predicates(scope),
        )
        if scope.supplier_ids is not None:
            stmt = stmt.where(lot_supplier_in(scope.supplier_ids))
        return stmt

    @staticmethod
    def _orders_scoped(
        stmt: Select[*_SelectCols],
        *,
        tenant_id: UUID,
        scope: FactFilter,
    ) -> Select[*_SelectCols]:
        """Non-cancelled lines on confirmed, non-cancelled purchase orders.

        Orders are site grain: a barn filter cannot narrow them, and a stage filter uses the site's stage.
        """
        stmt = (
            stmt.select_from(PurchaseOrderLine)
            .join(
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
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrder.confirmed_at.is_not(None),
                PurchaseOrder.cancelled_at.is_(None),
                PurchaseOrderLine.cancelled_at.is_(None),
                *item_predicates(scope),
            )
        )
        if scope.site_ids is not None:
            stmt = stmt.where(Site.id.in_(scope.site_ids))
        if scope.supplier_ids is not None:
            stmt = stmt.where(PurchaseOrder.supplier_id.in_(scope.supplier_ids))
        if scope.stage_ids is not None:
            stmt = stmt.where(Site.production_stage_id.in_(scope.stage_ids))
        return stmt

    def period_totals(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        *,
        tenant_id: UUID,
        granularity: str,
        since: datetime,
        until: datetime,
        scope: FactFilter,
        grain: str = GRAIN_SITE,
    ) -> tuple[TrackingPeriodTotal, ...]:
        """Totals per item, place, and period; orders only at site grain."""
        columns = _columns(grain)
        totals: dict[_PeriodKey, TrackingPeriodTotal] = {}

        movement_period = _period_bucket(granularity, InputTransaction.occurred_at)
        movements = (
            self._ledger_scoped(
                select(
                    *(column.label(name) for name, column in columns.items()),
                    movement_period.label("period_start"),
                    _movement_total(MOVEMENT_TYPE_CONSUMPTION, -InputTransaction.quantity).label("consumed"),
                    _movement_total(MOVEMENT_TYPE_RECEIPT, InputTransaction.quantity).label("from_suppliers"),
                    _movement_total(MOVEMENT_TYPE_TRANSFER_IN, InputTransaction.quantity).label("from_transfers"),
                ),
                tenant_id=tenant_id,
                scope=scope,
                grain=grain,
            )
            .where(InputTransaction.occurred_at >= since, InputTransaction.occurred_at <= until)
            .group_by(*columns.values(), movement_period)
        )
        # Positional reads and one scope per place: thousands of period rows share few places.
        names = list(columns)
        width, site_at = len(names), names.index("site_id")
        barn_at = names.index("barn_id") if "barn_id" in columns else None
        scopes: dict[tuple[Any, ...], TrackingScope] = {}
        for row in self._session.connection().execute(movements).all():
            place_key = (row[0], row[site_at], None if barn_at is None else row[barn_at])
            scope_row = scopes.get(place_key)
            if scope_row is None:
                scope_row = scopes[place_key] = _scope_of(row)
            period_start = row[width]
            totals[(*scope_row.key, period_start)] = TrackingPeriodTotal(
                scope=scope_row,
                period_start=period_start,
                ordered=_ZERO,
                consumed=_decimal(row[width + 1]),
                received_from_suppliers=_decimal(row[width + 2]),
                received_from_transfers=_decimal(row[width + 3]),
            )

        if grain == GRAIN_BARN:
            return tuple(totals.values())

        order_day = _order_day()
        order_period = _day_bucket(granularity, order_day)
        # Lines are written in the supplier's unit; ledger quantities are in the item's base unit.
        # Group by the line unit so each group converts once, then sum in base units.
        orders = (
            self._orders_scoped(
                select(
                    *(column.label(name) for name, column in columns.items()),
                    order_period.label("period_start"),
                    PurchaseOrderLine.qty_uom.label("line_uom"),
                    FeedIngredient.sack_weight.label("sack_weight"),
                    func.coalesce(func.sum(PurchaseOrderLine.qty_ordered), 0).label("ordered"),
                ),
                tenant_id=tenant_id,
                scope=scope,
            )
            .outerjoin(
                FeedIngredient,
                and_(
                    FeedIngredient.tenant_id == InventoryItem.tenant_id,
                    FeedIngredient.id == InventoryItem.id,
                ),
            )
            .where(order_day >= since.date(), order_day <= until.date())
            .group_by(*columns.values(), order_period, PurchaseOrderLine.qty_uom, FeedIngredient.sack_weight)
        )
        order_rows = self._session.execute(orders).all()
        conversions = (
            self._conversion_factors(tenant_id) if any(r.line_uom != r.quantity_uom for r in order_rows) else {}
        )
        ordered: dict[_PeriodKey, Decimal] = {}
        for row in order_rows:
            key = (row.item_id, row.site_id, row.period_start)
            factor = line_to_base_factor(
                line_uom=row.line_uom,
                base_uom=row.quantity_uom,
                sack_weight=None if row.sack_weight is None else Decimal(str(row.sack_weight)),
                conversions=_item_conversions(conversions, row.item_id),
            )
            ordered[key] = ordered.get(key, _ZERO) + Decimal(str(row.ordered)) * factor
            if key not in totals:
                totals[key] = _empty_total(row)
        for key, quantity in ordered.items():
            totals[key] = replace(totals[key], ordered=quantity)

        return tuple(totals.values())

    def _conversion_factors(self, tenant_id: UUID) -> dict[UUID | None, dict[tuple[str, str], Decimal]]:
        """Catalog conversions by item (``None`` = tenant-wide), for lines not in the base unit."""
        factors: dict[UUID | None, dict[tuple[str, str], Decimal]] = {}
        for conversion in self._session.execute(
            select(UomConversion).where(UomConversion.tenant_id == tenant_id)
        ).scalars():
            factors.setdefault(conversion.item_id, {})[(conversion.from_uom, conversion.to_uom)] = Decimal(
                conversion.factor
            )
        return factors

    def first_activity_dates(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        grain: str = GRAIN_SITE,
        as_of: datetime | None = None,
    ) -> dict[tuple[UUID, UUID], date]:
        """Earliest site-local activity per item and place (orders count only at site grain).

        Receipts and consumption come from the per-bin ledger pass shared with
        :meth:`on_hand_by_place`; only transfers, which need the source place, are joined
        leg by leg.
        """
        place = _place_id(grain)
        activity = self._place_activity(
            tenant_id=tenant_id, scope=scope, grain=grain, as_of=as_of or datetime.now(tz=UTC)
        )
        first: dict[tuple[UUID, UUID], date] = {
            key: first_date for key, (first_date, _) in activity.items() if first_date is not None
        }
        statements: list[Any] = [
            self._ledger_scoped(
                select(
                    InputTransaction.item_id, place, cast(func.min(_site_local(InputTransaction.occurred_at)), Date)
                ),
                tenant_id=tenant_id,
                scope=scope,
                grain=grain,
                transfers_only=True,
            ).group_by(InputTransaction.item_id, place),
        ]
        if grain == GRAIN_SITE:
            statements.append(
                self._orders_scoped(
                    select(
                        PurchaseOrderLine.item_id,
                        Site.id,
                        cast(func.min(_order_day()), Date),
                    ),
                    tenant_id=tenant_id,
                    scope=scope,
                ).group_by(PurchaseOrderLine.item_id, Site.id)
            )
        for stmt in statements:
            for item_pk, place_pk, first_date in self._session.execute(stmt).all():
                key = (item_pk, place_pk)
                first[key] = min(first_date, first.get(key, first_date))
        return first

    def on_hand_by_place(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        grain: str,
        as_of: datetime,
    ) -> dict[tuple[UUID, UUID], Decimal]:
        """Signed quantity on hand at ``as_of`` per item and place, from the shared per-bin pass."""
        activity = self._place_activity(tenant_id=tenant_id, scope=scope, grain=grain, as_of=as_of)
        return {key: on_hand for key, (_, on_hand) in activity.items()}

    def _place_activity(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        grain: str,
        as_of: datetime,
    ) -> dict[tuple[UUID, UUID], tuple[date | None, Decimal]]:
        """First receipt or consumption and the balance per item and place, in one pass over the ledger.

        Each needs every leg, so the Panel summary pays for one scan instead of two. Reversed
        legs do not start history, but stay in the balance, where their correction nets them.
        """
        cache_key = (tenant_id, scope, grain, as_of)
        cached = self._activity_cache.get(cache_key)
        if cached is not None:
            return cached
        direct = and_(InputTransaction.movement_type.in_(_DIRECT_MOVEMENT_TYPES), not_reversed(tenant_id))
        per_bin = (
            select(
                InputTransaction.tenant_id.label("tenant_id"),
                InputTransaction.item_id.label("item_id"),
                InputTransaction.bin_id.label("bin_id"),
                func.min(InputTransaction.occurred_at).filter(direct).label("first_at"),
                func.sum(InputTransaction.quantity).filter(InputTransaction.occurred_at <= as_of).label("on_hand"),
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                *([lot_supplier_in(scope.supplier_ids)] if scope.supplier_ids is not None else []),
            )
            .group_by(InputTransaction.tenant_id, InputTransaction.item_id, InputTransaction.bin_id)
            .subquery("bin_activity")
        )
        place = _place_id(grain)
        stmt = (
            _join_places(
                select(
                    per_bin.c.item_id,
                    place,
                    cast(func.min(_site_local(per_bin.c.first_at)), Date),
                    func.coalesce(func.sum(per_bin.c.on_hand), 0),
                ).select_from(per_bin),
                tenant=per_bin.c.tenant_id,
                bin_id=per_bin.c.bin_id,
                item_id=per_bin.c.item_id,
            )
            # A constant on the subquery's tenant column keeps every tenant equality from being
            # planned as a join of its own, which would multiply the bins by the pens.
            .where(per_bin.c.tenant_id == tenant_id, *place_predicates(scope))
            .group_by(per_bin.c.item_id, place)
        )
        found: dict[tuple[UUID, UUID], tuple[date | None, Decimal]] = {
            (item_pk, place_pk): (first_date, _decimal(on_hand))
            for item_pk, place_pk, first_date, on_hand in self._session.connection().execute(stmt).all()
        }
        self._activity_cache[cache_key] = found
        return found

    def pending_drafts(self, *, tenant_id: UUID, scope: FactFilter) -> int:
        """Draft replenishment requests whose policy bin is inside ``scope``.

        A policy has no supplier; a supplier filter matches the item's catalog supplier.
        """
        stmt = _join_places(
            select(func.count())
            .select_from(ReplenishmentRequest)
            .join(
                StockPolicy,
                and_(
                    StockPolicy.tenant_id == ReplenishmentRequest.tenant_id,
                    StockPolicy.id == ReplenishmentRequest.stock_policy_id,
                ),
            ),
            tenant=StockPolicy.tenant_id,
            bin_id=StockPolicy.bin_id,
            item_id=StockPolicy.item_id,
        ).where(
            ReplenishmentRequest.tenant_id == tenant_id,
            ReplenishmentRequest.status == "draft",
            *place_predicates(scope),
        )
        if scope.supplier_ids is not None:
            stmt = stmt.where(InventoryItem.supplier_id.in_(scope.supplier_ids))
        return int(self._session.execute(stmt).scalar_one())
