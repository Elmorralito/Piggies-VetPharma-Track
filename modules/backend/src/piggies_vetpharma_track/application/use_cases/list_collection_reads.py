"""Collection GET use cases for transfers, counts, and replenishment."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    InventoryCountSnapshot,
    InventoryCountWriter,
)
from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.replenishment_request import (
    ReplenishmentRequestSnapshot,
    ReplenishmentRequestWriter,
)
from piggies_vetpharma_track.application.ports.stock_policy import StockPolicySnapshot, StockPolicyWriter
from piggies_vetpharma_track.application.ports.stock_transfer import (
    StockTransferSnapshot,
    StockTransferWriter,
)


@dataclass(frozen=True, slots=True)
class ListTransfersCommand:
    """class ListTransfersCommand."""

    limit: int = 50
    cursor: str | None = None
    status: str | None = None


class ListTransfersHandler:
    """class ListTransfersHandler."""

    def __init__(self, *, writer: StockTransferWriter) -> None:
        self._writer = writer

    def handle(self, *, tenant_id: UUID, command: ListTransfersCommand) -> PageResult[StockTransferSnapshot]:
        """function handle."""
        return self._writer.list(
            tenant_id=tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            status=command.status,
        )


@dataclass(frozen=True, slots=True)
class GetTransferCommand:
    """class GetTransferCommand."""

    transfer_id: UUID


class GetTransferHandler:
    """class GetTransferHandler."""

    def __init__(self, *, writer: StockTransferWriter) -> None:
        self._writer = writer

    def handle(self, *, tenant_id: UUID, command: GetTransferCommand) -> StockTransferSnapshot:
        """function handle."""
        return self._writer.get(tenant_id=tenant_id, transfer_id=command.transfer_id)


@dataclass(frozen=True, slots=True)
class ListCountsCommand:
    """class ListCountsCommand."""

    limit: int = 50
    cursor: str | None = None
    status: str | None = None


class ListCountsHandler:
    """class ListCountsHandler."""

    def __init__(self, *, writer: InventoryCountWriter) -> None:
        self._writer = writer

    def handle(self, *, tenant_id: UUID, command: ListCountsCommand) -> PageResult[InventoryCountSnapshot]:
        """function handle."""
        return self._writer.list(
            tenant_id=tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            status=command.status,
        )


@dataclass(frozen=True, slots=True)
class GetCountCommand:
    """class GetCountCommand."""

    count_id: UUID


class GetCountHandler:
    """class GetCountHandler."""

    def __init__(self, *, writer: InventoryCountWriter) -> None:
        self._writer = writer

    def handle(self, *, tenant_id: UUID, command: GetCountCommand) -> InventoryCountSnapshot:
        """function handle."""
        return self._writer.get(tenant_id=tenant_id, count_id=command.count_id)


@dataclass(frozen=True, slots=True)
class ListReplenishmentRequestsCommand:
    """class ListReplenishmentRequestsCommand."""

    limit: int = 50
    cursor: str | None = None
    status: str | None = None


class ListReplenishmentRequestsHandler:
    """class ListReplenishmentRequestsHandler."""

    def __init__(self, *, writer: ReplenishmentRequestWriter) -> None:
        self._writer = writer

    def handle(
        self, *, tenant_id: UUID, command: ListReplenishmentRequestsCommand
    ) -> PageResult[ReplenishmentRequestSnapshot]:
        """function handle."""
        return self._writer.list(
            tenant_id=tenant_id,
            page=PageRequest(limit=command.limit, cursor=command.cursor),
            status=command.status,
        )


@dataclass(frozen=True, slots=True)
class GetReplenishmentRequestCommand:
    """class GetReplenishmentRequestCommand."""

    request_id: UUID


class GetReplenishmentRequestHandler:
    """class GetReplenishmentRequestHandler."""

    def __init__(self, *, writer: ReplenishmentRequestWriter) -> None:
        self._writer = writer

    def handle(self, *, tenant_id: UUID, command: GetReplenishmentRequestCommand) -> ReplenishmentRequestSnapshot:
        """function handle."""
        return self._writer.get(tenant_id=tenant_id, request_id=command.request_id)


@dataclass(frozen=True, slots=True)
class ListStockPoliciesCommand:
    """class ListStockPoliciesCommand."""

    bin_id: UUID | None = None
    item_id: UUID | None = None


class ListStockPoliciesHandler:
    """class ListStockPoliciesHandler."""

    def __init__(self, *, writer: StockPolicyWriter) -> None:
        self._writer = writer

    def handle(self, *, tenant_id: UUID, command: ListStockPoliciesCommand) -> tuple[StockPolicySnapshot, ...]:
        """function handle."""
        return self._writer.list(
            tenant_id=tenant_id,
            bin_id=command.bin_id,
            item_id=command.item_id,
        )
