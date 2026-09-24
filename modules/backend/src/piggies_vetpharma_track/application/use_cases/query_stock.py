"""Query derived stock and bin contents from the ledger (FR-4.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.stock_query import (
    BinContentResult,
    ConsumptionQuery,
    ConsumptionResult,
    QueryLatencyRecorder,
    StockOnHandQuery,
    StockOnHandResult,
    StockQuery,
)


@dataclass(frozen=True, slots=True)
class QueryStockOnHandCommand:
    """class QueryStockOnHandCommand."""

    item_id: UUID
    bin_id: UUID
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class QueryBinContentsCommand:
    """class QueryBinContentsCommand."""

    bin_id: UUID
    as_of: datetime | None = None
    limit: int = 50
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class QueryConsumptionCommand:
    """class QueryConsumptionCommand."""

    item_id: UUID
    bin_id: UUID
    days: int = 90


class QueryStockHandler:
    """Read-only stock queries with latency recording."""

    def __init__(
        self,
        *,
        stock: StockQuery,
        latency: QueryLatencyRecorder,
    ) -> None:
        self._stock = stock
        self._latency = latency

    def stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        command: QueryStockOnHandCommand,
    ) -> StockOnHandResult:
        """function stock_on_hand."""
        result = self._stock.stock_on_hand(
            tenant_id=tenant_id,
            query=StockOnHandQuery(
                item_id=command.item_id,
                bin_id=command.bin_id,
                as_of=command.as_of,
            ),
        )
        self._latency.record(query_name="stock_on_hand", duration_ms=result.duration_ms)
        return result

    def bin_contents(
        self,
        *,
        tenant_id: UUID,
        command: QueryBinContentsCommand,
    ) -> BinContentResult:
        """function bin_contents."""
        result = self._stock.bin_contents(
            tenant_id=tenant_id,
            bin_id=command.bin_id,
            as_of=command.as_of,
            limit=command.limit,
            cursor=command.cursor,
        )
        self._latency.record(query_name="bin_contents", duration_ms=result.duration_ms)
        return result

    def consumption(
        self,
        *,
        tenant_id: UUID,
        command: QueryConsumptionCommand,
    ) -> ConsumptionResult:
        """function consumption."""
        result = self._stock.consumption(
            tenant_id=tenant_id,
            query=ConsumptionQuery(
                item_id=command.item_id,
                bin_id=command.bin_id,
                days=command.days,
            ),
        )
        self._latency.record(query_name="consumption", duration_ms=result.duration_ms)
        return result

    def latency_p95_ms(self, *, query_name: str | None = None) -> float | None:
        """Expose recorded p95 for API instrumentation."""
        return self._latency.p95_ms(query_name=query_name)
