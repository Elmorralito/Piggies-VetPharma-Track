"""SQLAlchemy adapter: physical inventory counts (FR-6.1–6.4)."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.inventory_count import (
    AdjustInventoryCountLineRequest,
    AdjustInventoryCountLineResult,
    BinDueForCount,
    CloseInventoryCountRequest,
    CountLineSnapshot,
    InventoryCountSnapshot,
    OpenInventoryCountRequest,
    UnadjustedVarianceException,
    UpsertInventoryCountLineRequest,
)
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.domain.counts import (
    STATUS_CLOSED,
    STATUS_OPEN,
    AdjustmentLotUnavailableError,
    CountLineAlreadyAdjustedError,
    CountNotFoundError,
    assert_can_adjust_closed_line,
    assert_can_close,
    assert_can_edit_lines,
    derive_variance,
)
from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_ADJUSTMENT,
    assert_signed_quantity_for_movement,
)
from piggies_vetpharma_track.domain.lots.errors import InsufficientStockError
from piggies_vetpharma_track.domain.lots.fefo import LotAvailability, allocate_fefo
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.infrastructure.persistence.lot_locks import (
    lock_inventory_lots_fefo,
    lot_ledger_balances,
)
from piggies_vetpharma_track.infrastructure.persistence.models.counts import (
    InventoryCount,
    InventoryCountLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    bins_in_sites_subquery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox


def _line_snapshot(
    line: InventoryCountLine,
    *,
    adjustment_transaction_id: UUID | None = None,
) -> CountLineSnapshot:
    """Map a count line ORM row to a snapshot with derived variance."""
    variance: Decimal | None = None
    if line.expected_qty is not None:
        variance = derive_variance(
            counted_qty=line.counted_qty,
            expected_qty=line.expected_qty,
        )
    return CountLineSnapshot(
        line_id=line.id,
        item_id=line.item_id,
        counted_qty=line.counted_qty,
        expected_qty=line.expected_qty,
        quantity_uom=line.quantity_uom,
        variance=variance,
        adjustment_transaction_id=adjustment_transaction_id,
    )


def _snapshot(
    count: InventoryCount,
    lines: Sequence[InventoryCountLine],
    *,
    adjustment_by_line: dict[UUID, UUID] | None = None,
) -> InventoryCountSnapshot:
    """Map a count header and its lines to an immutable snapshot."""
    adj = adjustment_by_line or {}
    return InventoryCountSnapshot(
        count_id=count.id,
        bin_id=count.bin_id,
        status=count.status,
        opened_at=count.opened_at,
        closed_at=count.closed_at,
        lines=tuple(_line_snapshot(line, adjustment_transaction_id=adj.get(line.id)) for line in lines),
    )


class SqlAlchemyInventoryCountWriter:
    """Open counts, upsert lines, close with ledger snapshots, post adjustments."""

    def __init__(self, session: Session) -> None:
        """Bind the writer to a request-scoped SQLAlchemy session."""
        self._session = session

    def get(
        self,
        *,
        tenant_id: UUID,
        count_id: UUID,
    ) -> InventoryCountSnapshot:
        """Load a count header with lines for detail reads and authZ checks."""
        count = self._session.execute(
            select(InventoryCount).where(
                InventoryCount.tenant_id == tenant_id,
                InventoryCount.id == count_id,
            )
        ).scalar_one_or_none()
        if count is None:
            raise CountNotFoundError(details={"count_id": str(count_id)})
        lines = self._load_lines(tenant_id=tenant_id, count_id=count.id)
        return _snapshot(
            count=count,
            lines=lines,
            adjustment_by_line=self._adjustment_ids(tenant_id, lines),
        )

    def list(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
        site_ids: Collection[UUID] | None = None,
    ) -> PageResult[InventoryCountSnapshot]:
        """function list."""
        limit = page.clamped_limit()
        statement = select(InventoryCount).where(InventoryCount.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(InventoryCount.status == status)
        if site_ids is not None:
            if not site_ids:
                return PageResult(items=(), next_cursor=None)
            statement = statement.where(
                InventoryCount.bin_id.in_(bins_in_sites_subquery(tenant_id=tenant_id, site_ids=site_ids)),
            )
        if page.cursor is not None:
            cursor_at, cursor_id = self._decode_count_cursor(page.cursor)
            statement = statement.where(
                or_(
                    InventoryCount.opened_at > cursor_at,
                    and_(
                        InventoryCount.opened_at == cursor_at,
                        InventoryCount.id > cursor_id,
                    ),
                )
            )
        statement = statement.order_by(
            InventoryCount.opened_at.asc(),
            InventoryCount.id.asc(),
        ).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"opened_at": last.opened_at.isoformat(), "id": str(last.id)})
        return PageResult(
            items=tuple(_snapshot(count=row, lines=[]) for row in page_rows),
            next_cursor=next_cursor,
        )

    @staticmethod
    def _decode_count_cursor(cursor: str) -> tuple[datetime, UUID]:
        """Decode `(opened_at, id)` pagination cursor for inventory counts."""
        try:
            parts = decode_cursor(cursor)
            return datetime.fromisoformat(parts["opened_at"]), UUID(parts["id"])
        except (CursorDecodeError, KeyError, ValueError) as exc:
            raise InvalidCursorError("invalid list cursor") from exc

    def list_unadjusted_variances(
        self,
        *,
        tenant_id: UUID,
        limit: int,
        tolerance: Decimal = Decimal("0"),
    ) -> tuple[UnadjustedVarianceException, ...]:
        """Closed lines with |variance| above tolerance and no count-sourced adjustment."""
        clamped = max(1, min(limit, 200))
        tol = max(Decimal("0"), tolerance)
        adjusted_line_ids = (
            select(InputTransaction.source_count_line_id)
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.source_count_line_id.is_not(None),
            )
            .distinct()
        )
        statement = (
            select(InventoryCount, InventoryCountLine)
            .join(
                InventoryCountLine,
                and_(
                    InventoryCountLine.tenant_id == InventoryCount.tenant_id,
                    InventoryCountLine.count_id == InventoryCount.id,
                ),
            )
            .where(
                InventoryCount.tenant_id == tenant_id,
                InventoryCount.status == STATUS_CLOSED,
                InventoryCountLine.expected_qty.is_not(None),
                InventoryCountLine.id.not_in(adjusted_line_ids),
            )
            .order_by(
                InventoryCount.closed_at.asc(),
                InventoryCount.id.asc(),
                InventoryCountLine.item_id.asc(),
            )
            .limit(clamped * 5)
        )
        rows = self._session.execute(statement).all()
        exceptions: list[UnadjustedVarianceException] = []
        for count, line in rows:
            assert line.expected_qty is not None
            assert count.closed_at is not None
            variance = derive_variance(
                counted_qty=line.counted_qty,
                expected_qty=line.expected_qty,
            )
            if abs(variance) <= tol:
                continue
            exceptions.append(
                UnadjustedVarianceException(
                    count_id=count.id,
                    line_id=line.id,
                    bin_id=count.bin_id,
                    item_id=line.item_id,
                    counted_qty=line.counted_qty,
                    expected_qty=line.expected_qty,
                    variance=variance,
                    quantity_uom=line.quantity_uom,
                    closed_at=count.closed_at,
                )
            )
            if len(exceptions) >= clamped:
                break
        return tuple(exceptions)

    def list_bins_due_for_count(
        self,
        *,
        tenant_id: UUID,
        stale_days: int,
        limit: int,
        as_of: datetime,
    ) -> tuple[BinDueForCount, ...]:
        """Bins whose newest closed count is older than the stale window."""
        clamped = max(1, min(limit, 200))
        days = max(1, stale_days)
        last_closed = (
            select(
                InventoryCount.bin_id.label("bin_id"),
                func.max(InventoryCount.closed_at).label("last_closed_at"),
            )
            .where(
                InventoryCount.tenant_id == tenant_id,
                InventoryCount.status == STATUS_CLOSED,
                InventoryCount.closed_at.is_not(None),
            )
            .group_by(InventoryCount.bin_id)
            .subquery()
        )
        statement = (
            select(last_closed.c.bin_id, last_closed.c.last_closed_at)
            .where(last_closed.c.last_closed_at <= as_of - timedelta(days=days))
            .order_by(last_closed.c.last_closed_at.asc(), last_closed.c.bin_id.asc())
            .limit(clamped)
        )
        rows = self._session.execute(statement).all()
        due: list[BinDueForCount] = []
        for bin_id, last_closed_at in rows:
            delta = as_of - last_closed_at
            due.append(
                BinDueForCount(
                    bin_id=bin_id,
                    last_closed_at=last_closed_at,
                    days_since_last_count=max(0, delta.days),
                )
            )
        return tuple(due)

    def open(
        self,
        *,
        tenant_id: UUID,
        request: OpenInventoryCountRequest,
    ) -> InventoryCountSnapshot:
        """Insert an open count header at the requested bin."""
        row = InventoryCount(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            bin_id=request.bin_id,
            status=STATUS_OPEN,
            actor_user_id=request.actor_user_id,
            opened_at=request.opened_at,
        )
        self._session.add(row)
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="inventory_count.opened",
            aggregate_type="inventory_count",
            aggregate_id=row.id,
            payload={"count_id": str(row.id), "bin_id": str(row.bin_id)},
        )
        return _snapshot(row, [])

    def upsert_line(
        self,
        *,
        tenant_id: UUID,
        request: UpsertInventoryCountLineRequest,
    ) -> InventoryCountSnapshot:
        """Add or replace counted quantity on an open count; reject if closed."""
        count = self._lock_count(tenant_id=tenant_id, count_id=request.count_id)
        assert_can_edit_lines(current_status=count.status)

        if request.counted_qty < 0:
            raise ValueError("counted_qty must be non-negative")

        line = self._session.execute(
            select(InventoryCountLine)
            .where(
                InventoryCountLine.tenant_id == tenant_id,
                InventoryCountLine.count_id == request.count_id,
                InventoryCountLine.item_id == request.item_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if line is None:
            line = InventoryCountLine(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                count_id=request.count_id,
                item_id=request.item_id,
                counted_qty=request.counted_qty,
                expected_qty=None,
                quantity_uom=request.quantity_uom.strip(),
                entered_qty=request.entered_qty,
                entered_uom=request.entered_uom,
            )
            self._session.add(line)
        else:
            line.counted_qty = request.counted_qty
            line.quantity_uom = request.quantity_uom.strip()
            line.entered_qty = request.entered_qty
            line.entered_uom = request.entered_uom

        self._session.flush()
        lines = self._load_lines(tenant_id=tenant_id, count_id=count.id)
        return _snapshot(count, lines)

    def close(
        self,
        *,
        tenant_id: UUID,
        request: CloseInventoryCountRequest,
    ) -> InventoryCountSnapshot:
        """Snapshot expected ledger quantities, then lock the count as closed."""
        count = self._lock_count(tenant_id=tenant_id, count_id=request.count_id)
        assert_can_close(current_status=count.status)

        lines = self._load_lines(tenant_id=tenant_id, count_id=count.id, for_update=True)
        for line in lines:
            lock_inventory_lots_fefo(
                self._session,
                tenant_id=tenant_id,
                item_id=line.item_id,
                bin_id=count.bin_id,
            )
        on_hand_by_item = self._batch_stock_on_hand(
            tenant_id=tenant_id,
            item_ids=[line.item_id for line in lines],
            bin_id=count.bin_id,
            as_of=request.closed_at,
        )
        for line in lines:
            line.expected_qty = on_hand_by_item.get(line.item_id, Decimal("0"))
        # Snapshot while status is still open so closed-count immutability
        # triggers do not reject the expected_qty write.
        self._session.flush()

        count.status = STATUS_CLOSED
        count.closed_at = request.closed_at
        count.closed_by_user_id = request.closed_by_user_id
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="inventory_count.closed",
            aggregate_type="inventory_count",
            aggregate_id=count.id,
            payload={"count_id": str(count.id), "bin_id": str(count.bin_id)},
        )
        return _snapshot(count, lines, adjustment_by_line=self._adjustment_ids(tenant_id, lines))

    def adjust_line(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        request: AdjustInventoryCountLineRequest,
    ) -> AdjustInventoryCountLineResult:
        """Post a non-zero variance adjustment with FR-6.4 audit provenance."""
        count = self._lock_count(tenant_id=tenant_id, count_id=request.count_id)
        line = self._session.execute(
            select(InventoryCountLine)
            .where(
                InventoryCountLine.tenant_id == tenant_id,
                InventoryCountLine.id == request.line_id,
                InventoryCountLine.count_id == request.count_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if line is None:
            raise CountNotFoundError(
                message="Inventory count line not found",
                details={"line_id": str(request.line_id)},
            )

        existing = (
            self._session.execute(
                select(InputTransaction.id).where(
                    InputTransaction.tenant_id == tenant_id,
                    InputTransaction.source_count_line_id == line.id,
                )
            )
            .scalars()
            .first()
        )
        if existing is not None:
            raise CountLineAlreadyAdjustedError(
                details={
                    "line_id": str(line.id),
                    "transaction_id": str(existing),
                },
            )

        variance = assert_can_adjust_closed_line(
            count_status=count.status,
            counted_qty=line.counted_qty,
            expected_qty=line.expected_qty,
            reason_code=request.reason_code,
            approved_by_user_id=request.approved_by_user_id,
            actor_user_id=request.actor_user_id,
        )
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_ADJUSTMENT,
            quantity=variance,
        )

        allocations = self._resolve_adjustment_allocations(
            tenant_id=tenant_id,
            item_id=line.item_id,
            bin_id=count.bin_id,
            variance=variance,
        )

        txn_ids: list[UUID] = []
        for index, allocation in enumerate(allocations):
            lot_id: UUID = allocation[0]
            qty: Decimal = allocation[1]
            txn_id = uuid.uuid4()
            txn_ids.append(txn_id)
            self._session.add(
                InputTransaction(
                    tenant_id=tenant_id,
                    id=txn_id,
                    item_id=line.item_id,
                    bin_id=count.bin_id,
                    lot_id=lot_id,
                    movement_type=MOVEMENT_TYPE_ADJUSTMENT,
                    quantity=qty,
                    quantity_uom=line.quantity_uom,
                    occurred_at=request.occurred_at,
                    actor_user_id=request.actor_user_id,
                    approved_by_user_id=request.approved_by_user_id,
                    reason_code=request.reason_code.strip(),
                    source_count_line_id=line.id,
                    corrects_transaction_id=(request.corrects_transaction_id if index == 0 else None),
                )
            )
        self._session.flush()
        txn_id = txn_ids[0]
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="inventory_count.adjusted",
            aggregate_type="inventory_count",
            aggregate_id=count.id,
            payload={
                "count_id": str(count.id),
                "line_id": str(line.id),
                "transaction_id": str(txn_id),
                "transaction_ids": [str(tid) for tid in txn_ids],
                "variance": str(variance),
            },
        )

        lines = self._load_lines(tenant_id=tenant_id, count_id=count.id)
        snapshot = _snapshot(
            count,
            lines,
            adjustment_by_line=self._adjustment_ids(tenant_id, lines),
        )
        return AdjustInventoryCountLineResult(
            count=snapshot,
            transaction_id=txn_id,
            variance=variance,
        )

    def _lock_count(self, *, tenant_id: UUID, count_id: UUID) -> InventoryCount:
        """Load and row-lock a tenant-scoped count header."""
        count = self._session.execute(
            select(InventoryCount)
            .where(
                InventoryCount.tenant_id == tenant_id,
                InventoryCount.id == count_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if count is None:
            raise CountNotFoundError(details={"count_id": str(count_id)})
        return count

    def _load_lines(
        self,
        *,
        tenant_id: UUID,
        count_id: UUID,
        for_update: bool = False,
    ) -> Sequence[InventoryCountLine]:
        """Return count lines ordered by item, optionally locked for update."""
        stmt = (
            select(InventoryCountLine)
            .where(
                InventoryCountLine.tenant_id == tenant_id,
                InventoryCountLine.count_id == count_id,
            )
            .order_by(InventoryCountLine.item_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        return list(self._session.execute(stmt).scalars().all())

    def _resolve_adjustment_allocations(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        bin_id: UUID,
        variance: Decimal,
    ) -> Sequence[tuple[UUID, Decimal]]:
        """Allocate signed variance across FEFO lots; never leave lot_id null."""
        locked: Sequence[InventoryLot] = lock_inventory_lots_fefo(
            self._session,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=bin_id,
        )
        if not locked:
            raise AdjustmentLotUnavailableError(
                details={"item_id": str(item_id), "bin_id": str(bin_id)},
            )

        balances = lot_ledger_balances(
            self._session,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=bin_id,
            lot_ids=[lot.id for lot in locked],
        )

        if variance < 0:
            lots = [
                LotAvailability(
                    lot_id=lot.id,
                    quantity_on_hand=balances.get(lot.id, Decimal("0")),
                    expiry_date=lot.expiry_date,
                    received_at=lot.received_at,
                )
                for lot in locked
            ]
            try:
                return [
                    (alloc.lot_id, -alloc.quantity)
                    for alloc in allocate_fefo(
                        lots=lots,
                        quantity_needed=-variance,
                    )
                ]
            except InsufficientStockError as exc:
                raise AdjustmentLotUnavailableError(
                    message="Insufficient lot balance for negative variance adjustment",
                    details={
                        "item_id": str(item_id),
                        "bin_id": str(bin_id),
                        **exc.details,
                    },
                ) from exc

        # Positive variance: attribute to the earliest FEFO lot for the bin/item.
        return [(locked[0].id, variance)]

    def _stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
        bin_id: UUID,
        as_of: datetime,
    ) -> Decimal:
        """Derive on-hand stock from signed ledger facts as of a timestamp."""
        return self._batch_stock_on_hand(
            tenant_id=tenant_id,
            item_ids=[item_id],
            bin_id=bin_id,
            as_of=as_of,
        ).get(item_id, Decimal("0"))

    def _batch_stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        item_ids: Sequence[UUID],
        bin_id: UUID,
        as_of: datetime,
    ) -> dict[UUID, Decimal]:
        """One SUM query for all item keys at a bin (inventory-count close)."""
        if not item_ids:
            return {}
        rows = self._session.execute(
            select(
                InputTransaction.item_id,
                func.coalesce(func.sum(InputTransaction.quantity), 0),
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.bin_id == bin_id,
                InputTransaction.item_id.in_(item_ids),
                InputTransaction.occurred_at <= as_of,
            )
            .group_by(InputTransaction.item_id)
        ).all()
        return {item_id: Decimal(str(total)) for item_id, total in rows}

    def _adjustment_ids(
        self,
        tenant_id: UUID,
        lines: Sequence[InventoryCountLine],
    ) -> dict[UUID, UUID]:
        """Map count line ids to any posted adjustment transaction ids."""
        if not lines:
            return {}
        line_ids = [line.id for line in lines]
        rows = self._session.execute(
            select(InputTransaction.source_count_line_id, InputTransaction.id).where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.source_count_line_id.in_(line_ids),
            )
        ).all()
        return {line_id: txn_id for line_id, txn_id in rows if line_id is not None}
