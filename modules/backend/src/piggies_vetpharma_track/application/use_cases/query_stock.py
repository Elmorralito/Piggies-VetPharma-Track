"""Query derived stock and bin contents from the ledger (FR-4.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.stock_query import (
    BinContentResult,
    ConsumptionQuery,
    ConsumptionResult,
    QueryLatencyRecorder,
    StockOnHandQuery,
    StockOnHandResult,
    StockQuery,
)
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import (
    COUNTS_READ,
    FEED_MILL_READ,
    REPLENISHMENT_APPROVE,
    REPLENISHMENT_READ,
    STOCK_READ,
    TRANSFERS_READ,
)

BIN_STOCK_READ_PERMISSIONS: tuple[str, ...] = (
    STOCK_READ,
    COUNTS_READ,
    TRANSFERS_READ,
    REPLENISHMENT_READ,
    REPLENISHMENT_APPROVE,
    FEED_MILL_READ,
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
    """Read-only stock queries with latency recording and optional site-scoped authZ."""

    def __init__(
        self,
        *,
        stock: StockQuery,
        latency: QueryLatencyRecorder,
        authorizer: AuthorizeSiteScopedActionHandler | None = None,
    ) -> None:
        self._stock = stock
        self._latency = latency
        self._authorizer = authorizer

    def _authorize_bin(self, *, bin_id: UUID, context: AuthContext | None) -> None:
        if self._authorizer is None:
            return
        if context is None:
            raise AuthorizationError("Authentication context is required for bin stock reads")
        self._authorizer.assert_any_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=bin_id)),
            BIN_STOCK_READ_PERMISSIONS,
        )

    def stock_on_hand(
        self,
        *,
        tenant_id: UUID,
        command: QueryStockOnHandCommand,
        context: AuthContext | None = None,
    ) -> StockOnHandResult:
        """function stock_on_hand."""
        self._authorize_bin(bin_id=command.bin_id, context=context)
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
        context: AuthContext | None = None,
    ) -> BinContentResult:
        """function bin_contents."""
        self._authorize_bin(bin_id=command.bin_id, context=context)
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
        context: AuthContext | None = None,
    ) -> ConsumptionResult:
        """function consumption."""
        self._authorize_bin(bin_id=command.bin_id, context=context)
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
