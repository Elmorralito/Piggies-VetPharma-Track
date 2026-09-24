"""SQLAlchemy adapter: derived stock and bin-content queries (FR-4.4 / FR-9.3)."""

from __future__ import annotations

import math
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.pagination import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from piggies_vetpharma_track.application.ports.stock_query import (
    BinContentLine,
    BinContentResult,
    ConsumptionQuery,
    ConsumptionResult,
    StockOnHandQuery,
    StockOnHandResult,
)
from piggies_vetpharma_track.domain.ledger import derive_stock_on_hand
from piggies_vetpharma_track.domain.ledger.movement import MOVEMENT_TYPE_CONSUMPTION
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction


class SqlAlchemyStockQuery:
    """SUM signed ledger quantities — never reads a stored balance column."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        query: StockOnHandQuery,
    ) -> StockOnHandResult:
        """function stock_on_hand."""
        started = time.perf_counter()
        stmt = select(
            func.coalesce(func.sum(InputTransaction.quantity), 0),
            func.max(InputTransaction.quantity_uom),
        ).where(
            InputTransaction.tenant_id == tenant_id,
            InputTransaction.item_id == query.item_id,
            InputTransaction.bin_id == query.bin_id,
        )
        if query.as_of is not None:
            stmt = stmt.where(InputTransaction.occurred_at <= query.as_of)

        total, uom = self._session.execute(stmt).one()
        quantity = derive_stock_on_hand([Decimal(str(total))])
        duration_ms = (time.perf_counter() - started) * 1000.0
        return StockOnHandResult(
            quantity=quantity,
            quantity_uom=uom,
            duration_ms=duration_ms,
        )

    def bin_contents(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID,
        as_of: datetime | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> BinContentResult:
        """function bin_contents."""
        started = time.perf_counter()
        stmt = (
            select(
                InputTransaction.item_id,
                func.sum(InputTransaction.quantity),
                func.max(InputTransaction.quantity_uom),
            )
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.bin_id == bin_id,
            )
            .group_by(InputTransaction.item_id)
            .having(func.sum(InputTransaction.quantity) > 0)
        )
        if as_of is not None:
            stmt = stmt.where(InputTransaction.occurred_at <= as_of)
        if cursor is not None:
            try:
                parts = decode_cursor(cursor)
                cursor_item_id = UUID(parts["item_id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid bin contents cursor") from exc
            stmt = stmt.where(InputTransaction.item_id > cursor_item_id)

        stmt = stmt.order_by(InputTransaction.item_id.asc())
        page_limit = DEFAULT_PAGE_LIMIT if limit is None else max(1, min(limit, MAX_PAGE_LIMIT))
        stmt = stmt.limit(page_limit + 1)

        lines: list[BinContentLine] = []
        for item_id, total, uom in self._session.execute(stmt).all():
            quantity = derive_stock_on_hand([Decimal(str(total))])
            lines.append(
                BinContentLine(
                    item_id=item_id,
                    quantity=quantity,
                    quantity_uom=uom,
                )
            )
        duration_ms = (time.perf_counter() - started) * 1000.0
        next_cursor = None
        has_more = len(lines) > page_limit
        lines = lines[:page_limit]
        if has_more and lines:
            next_cursor = encode_cursor({"item_id": str(lines[-1].item_id)})
        return BinContentResult(
            lines=tuple(lines),
            duration_ms=duration_ms,
            next_cursor=next_cursor,
        )

    def consumption(
        self,
        *,
        tenant_id: UUID,
        query: ConsumptionQuery,
    ) -> ConsumptionResult:
        """function consumption."""
        started = time.perf_counter()
        days = max(1, min(query.days, 365))
        window_start = datetime.now(tz=UTC) - timedelta(days=days)
        stmt = select(
            func.coalesce(func.sum(func.abs(InputTransaction.quantity)), 0),
            func.max(InputTransaction.quantity_uom),
        ).where(
            InputTransaction.tenant_id == tenant_id,
            InputTransaction.item_id == query.item_id,
            InputTransaction.bin_id == query.bin_id,
            InputTransaction.movement_type == MOVEMENT_TYPE_CONSUMPTION,
            InputTransaction.occurred_at >= window_start,
        )
        total, uom = self._session.execute(stmt).one()
        quantity = Decimal(str(total))
        average = (quantity / Decimal(days)).quantize(Decimal("0.0001"))
        duration_ms = (time.perf_counter() - started) * 1000.0
        return ConsumptionResult(
            quantity=quantity,
            quantity_uom=uom,
            days=days,
            average_daily_demand=average,
            duration_ms=duration_ms,
        )


class InMemoryQueryLatencyRecorder:
    """Collect timing samples and expose p95 for FR-4.4 instrumentation."""

    def __init__(self) -> None:
        self.samples: list[tuple[str, float]] = []

    def record(self, *, query_name: str, duration_ms: float) -> None:
        """function record."""
        self.samples.append((query_name, duration_ms))

    def p95_ms(self, *, query_name: str | None = None) -> float | None:
        """function p95_ms."""
        values = [duration for name, duration in self.samples if query_name is None or name == query_name]
        if not values:
            return None
        ordered = sorted(values)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return ordered[index]
