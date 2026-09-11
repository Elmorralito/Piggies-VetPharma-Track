"""SQLAlchemy adapter: derived stock and bin-content queries (FR-4.4)."""

from __future__ import annotations

import math
import time
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.stock_query import (
    BinContentLine,
    BinContentResult,
    StockOnHandQuery,
    StockOnHandResult,
)
from piggies_vetpharma_track.domain.ledger import derive_stock_on_hand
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

    def bin_contents(
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID,
        as_of: datetime | None = None,
    ) -> BinContentResult:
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
        )
        if as_of is not None:
            stmt = stmt.where(InputTransaction.occurred_at <= as_of)

        lines: list[BinContentLine] = []
        for item_id, total, uom in self._session.execute(stmt).all():
            quantity = derive_stock_on_hand([Decimal(str(total))])
            if quantity > 0:
                lines.append(
                    BinContentLine(
                        item_id=item_id,
                        quantity=quantity,
                        quantity_uom=uom,
                    )
                )
        duration_ms = (time.perf_counter() - started) * 1000.0
        lines.sort(key=lambda line: str(line.item_id))
        return BinContentResult(lines=tuple(lines), duration_ms=duration_ms)


class InMemoryQueryLatencyRecorder:
    """Collect timing samples and expose p95 for FR-4.4 instrumentation."""

    def __init__(self) -> None:
        self.samples: list[tuple[str, float]] = []

    def record(self, *, query_name: str, duration_ms: float) -> None:
        self.samples.append((query_name, duration_ms))

    def p95_ms(self, *, query_name: str | None = None) -> float | None:
        values = [duration for name, duration in self.samples if query_name is None or name == query_name]
        if not values:
            return None
        ordered = sorted(values)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return ordered[index]
