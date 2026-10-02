"""SQLAlchemy adapter: ordered/received/consumed totals bucketed by site-local period."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any, TypeVarTuple
from uuid import UUID

from sqlalchemy import ColumnElement, Date, Select, and_, case, cast, exists, func, literal_column, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session, aliased

from piggies_vetpharma_track.application.ports.consumption_tracking import (
    TrackingPeriodTotal,
    TrackingScope,
)
from piggies_vetpharma_track.domain.consumption_tracking import TRACKING_GRANULARITIES
from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
    MOVEMENT_TYPE_TRANSFER_IN,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import PurchaseOrder, PurchaseOrderLine
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer

_DIRECT_MOVEMENT_TYPES = (MOVEMENT_TYPE_CONSUMPTION, MOVEMENT_TYPE_RECEIPT)
_ZERO = Decimal(0)
# SQLAlchemy 2.1 parameterizes Select by each column, so Select[Any] rejects a multi-column select.
_SelectCols = TypeVarTuple("_SelectCols")

_SCOPE_COLUMNS: dict[str, Any] = {
    "item_id": InventoryItem.id,
    "item_code": InventoryItem.code,
    "item_name": InventoryItem.name,
    "quantity_uom": InventoryItem.base_uom,
    "site_id": Site.id,
    "site_code": Site.code,
    "site_name": Site.name,
    "site_timezone": Site.timezone,
}

_PeriodKey = tuple[UUID, UUID, date]


def _site_local(timestamp: InstrumentedAttribute[Any]) -> ColumnElement[Any]:
    return func.timezone(Site.timezone, timestamp)


def _period_bucket(granularity: str, timestamp: InstrumentedAttribute[Any]) -> ColumnElement[Any]:
    if granularity not in TRACKING_GRANULARITIES and granularity != "day":
        raise ValueError(f"unknown tracking granularity: {granularity}")
    # Validated literal: a bound parameter would render differently in SELECT and GROUP BY.
    return cast(func.date_trunc(literal_column(f"'{granularity}'"), _site_local(timestamp)), Date)


def _inbound_from_other_site() -> ColumnElement[bool]:
    """Transfer-in legs whose source bin sits at a different site (intra-site moves are not receipts)."""
    source_bin, source_pen, source_barn = aliased(Bin), aliased(Pen), aliased(Barn)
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
                source_barn.site_id != Site.id,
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
    return TrackingScope(
        item_id=row.item_id,
        item_code=row.item_code,
        item_name=row.item_name,
        quantity_uom=row.quantity_uom,
        site_id=row.site_id,
        site_code=row.site_code,
        site_name=row.site_name,
        site_timezone=row.site_timezone,
    )


def _empty_total(row: Any) -> TrackingPeriodTotal:
    return TrackingPeriodTotal(
        scope=_scope_of(row),
        period_start=row.period_start,
        ordered=_ZERO,
        consumed=_ZERO,
        received_from_suppliers=_ZERO,
        received_from_transfers=_ZERO,
    )


class SqlAlchemyConsumptionTrackingQuery:
    """Ledger movements joined up the bin → site hierarchy, plus confirmed PO lines by destination site."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _ledger_scoped(
        stmt: Select[*_SelectCols],
        *,
        tenant_id: UUID,
        site_id: UUID | None,
        item_id: UUID | None,
    ) -> Select[*_SelectCols]:
        stmt = (
            stmt.select_from(InputTransaction)
            .join(
                Bin,
                and_(Bin.tenant_id == InputTransaction.tenant_id, Bin.id == InputTransaction.bin_id),
            )
            .join(Pen, and_(Pen.tenant_id == Bin.tenant_id, Pen.id == Bin.pen_id))
            .join(Barn, and_(Barn.tenant_id == Pen.tenant_id, Barn.id == Pen.barn_id))
            .join(Site, and_(Site.tenant_id == Barn.tenant_id, Site.id == Barn.site_id))
            .where(
                InputTransaction.tenant_id == tenant_id,
                or_(InputTransaction.movement_type.in_(_DIRECT_MOVEMENT_TYPES), _inbound_from_other_site()),
            )
        )
        if site_id is not None:
            stmt = stmt.where(Site.id == site_id)
        if item_id is not None:
            stmt = stmt.where(InputTransaction.item_id == item_id)
        return stmt

    @staticmethod
    def _orders_scoped(
        stmt: Select[*_SelectCols],
        *,
        tenant_id: UUID,
        site_id: UUID | None,
        item_id: UUID | None,
    ) -> Select[*_SelectCols]:
        """Non-cancelled lines on confirmed, non-cancelled purchase orders."""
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
            .where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrder.confirmed_at.is_not(None),
                PurchaseOrder.cancelled_at.is_(None),
                PurchaseOrderLine.cancelled_at.is_(None),
            )
        )
        if site_id is not None:
            stmt = stmt.where(Site.id == site_id)
        if item_id is not None:
            stmt = stmt.where(PurchaseOrderLine.item_id == item_id)
        return stmt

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
        """function period_totals."""
        totals: dict[_PeriodKey, TrackingPeriodTotal] = {}

        movement_period = _period_bucket(granularity, InputTransaction.occurred_at)
        movements = (
            self._ledger_scoped(
                select(
                    *(column.label(name) for name, column in _SCOPE_COLUMNS.items()),
                    movement_period.label("period_start"),
                    _movement_total(MOVEMENT_TYPE_CONSUMPTION, -InputTransaction.quantity).label("consumed"),
                    _movement_total(MOVEMENT_TYPE_RECEIPT, InputTransaction.quantity).label("from_suppliers"),
                    _movement_total(MOVEMENT_TYPE_TRANSFER_IN, InputTransaction.quantity).label("from_transfers"),
                ),
                tenant_id=tenant_id,
                site_id=site_id,
                item_id=item_id,
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == InputTransaction.tenant_id,
                    InventoryItem.id == InputTransaction.item_id,
                ),
            )
            .where(InputTransaction.occurred_at >= since, InputTransaction.occurred_at <= until)
            .group_by(*_SCOPE_COLUMNS.values(), movement_period)
        )
        for row in self._session.execute(movements).all():
            totals[(row.item_id, row.site_id, row.period_start)] = replace(
                _empty_total(row),
                consumed=Decimal(str(row.consumed)),
                received_from_suppliers=Decimal(str(row.from_suppliers)),
                received_from_transfers=Decimal(str(row.from_transfers)),
            )

        order_period = _period_bucket(granularity, PurchaseOrder.confirmed_at)
        orders = (
            self._orders_scoped(
                select(
                    *(column.label(name) for name, column in _SCOPE_COLUMNS.items()),
                    order_period.label("period_start"),
                    func.coalesce(func.sum(PurchaseOrderLine.qty_ordered), 0).label("ordered"),
                ),
                tenant_id=tenant_id,
                site_id=site_id,
                item_id=item_id,
            )
            .join(
                InventoryItem,
                and_(
                    InventoryItem.tenant_id == PurchaseOrderLine.tenant_id,
                    InventoryItem.id == PurchaseOrderLine.item_id,
                ),
            )
            .where(PurchaseOrder.confirmed_at >= since, PurchaseOrder.confirmed_at <= until)
            .group_by(*_SCOPE_COLUMNS.values(), order_period)
        )
        for row in self._session.execute(orders).all():
            key = (row.item_id, row.site_id, row.period_start)
            totals[key] = replace(totals.get(key) or _empty_total(row), ordered=Decimal(str(row.ordered)))

        return tuple(totals.values())

    def first_activity_dates(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID | None = None,
        item_id: UUID | None = None,
    ) -> dict[tuple[UUID, UUID], date]:
        """function first_activity_dates."""
        movements = self._ledger_scoped(
            select(InputTransaction.item_id, Site.id, cast(func.min(_site_local(InputTransaction.occurred_at)), Date)),
            tenant_id=tenant_id,
            site_id=site_id,
            item_id=item_id,
        ).group_by(InputTransaction.item_id, Site.id)
        orders = self._orders_scoped(
            select(PurchaseOrderLine.item_id, Site.id, cast(func.min(_site_local(PurchaseOrder.confirmed_at)), Date)),
            tenant_id=tenant_id,
            site_id=site_id,
            item_id=item_id,
        ).group_by(PurchaseOrderLine.item_id, Site.id)
        first: dict[tuple[UUID, UUID], date] = {}
        for stmt in (movements, orders):
            for item_pk, site_pk, first_date in self._session.execute(stmt).all():
                key = (item_pk, site_pk)
                first[key] = min(first_date, first.get(key, first_date))
        return first
