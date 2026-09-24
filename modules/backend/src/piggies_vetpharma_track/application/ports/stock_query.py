"""Port for derived stock and bin-content queries (FR-4.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class StockOnHandQuery:
    """Request stock for one item at one bin, optionally as of a time."""

    item_id: UUID
    bin_id: UUID
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class StockOnHandResult:
    """Derived on-hand quantity plus query timing for instrumentation."""

    quantity: Decimal
    quantity_uom: str | None
    duration_ms: float


@dataclass(frozen=True, slots=True)
class BinContentLine:
    """One item currently present in a bin (quantity > 0)."""

    item_id: UUID
    quantity: Decimal
    quantity_uom: str | None


@dataclass(frozen=True, slots=True)
class BinContentResult:
    """Current bin contents derived from ledger facts."""

    lines: tuple[BinContentLine, ...]
    duration_ms: float
    next_cursor: str | None = None


@dataclass(frozen=True, slots=True)
class ConsumptionQuery:
    """Request consumption rollup for one item at one bin over a day window."""

    item_id: UUID
    bin_id: UUID
    days: int = 90


@dataclass(frozen=True, slots=True)
class ConsumptionResult:
    """Absolute consumption quantity over the window (ledger-derived)."""

    quantity: Decimal
    quantity_uom: str | None
    days: int
    average_daily_demand: Decimal
    duration_ms: float


class StockQuery(Protocol):
    """Read stock exclusively from signed ``input_transaction`` sums."""

    def stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        query: StockOnHandQuery,
    ) -> StockOnHandResult:
        """Return SUM(quantity) for the item/bin, optionally as of ``as_of``."""

    def bin_contents(
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID,
        as_of: datetime | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> BinContentResult:
        """Return positive on-hand lines for a bin, optionally cursor-paginated."""

    def consumption(
        self,
        *,
        tenant_id: UUID,
        query: ConsumptionQuery,
    ) -> ConsumptionResult:
        """Sum absolute consumption movements over the last ``days``."""


class QueryLatencyRecorder(Protocol):
    """Record query durations for p95 instrumentation (FR-4.4)."""

    def record(self, *, query_name: str, duration_ms: float) -> None:
        """Persist or emit one timing sample."""

    def p95_ms(self, *, query_name: str | None = None) -> float | None:
        """Return the 95th percentile of recorded samples, if any."""
