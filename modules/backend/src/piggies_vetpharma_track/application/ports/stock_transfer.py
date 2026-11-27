"""Port: initiate, complete, and cancel paired stock transfers (FR-5.x)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class TransferQuantity:
    """Positive quantity with unit of measure and optional conversion snapshot."""

    quantity: Decimal
    quantity_uom: str
    entered_quantity: Decimal | None = None
    entered_uom: str | None = None
    conversion_factor: Decimal | None = None


@dataclass(frozen=True, slots=True)
class TransferRoute:
    """Item, lot, bins, and quantity moved by a transfer."""

    item_id: UUID
    lot_id: UUID
    source_bin_id: UUID
    destination_bin_id: UUID
    amount: TransferQuantity


@dataclass(frozen=True, slots=True)
class InitiateStockTransferRequest:
    """Create an initiated transfer header with no ledger legs."""

    route: TransferRoute
    initiated_at: datetime
    actor_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class TransferLegRefs:
    """Ledger transaction ids for the outbound and inbound legs."""

    outbound_transaction_id: UUID | None
    inbound_transaction_id: UUID | None


@dataclass(frozen=True, slots=True)
class TransferLifecycleTimes:
    """Lifecycle timestamps for a stock transfer."""

    initiated_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None


@dataclass(frozen=True, slots=True)
class StockTransferSnapshot:
    """Immutable view of a stock transfer after a write."""

    transfer_id: UUID
    status: str
    route: TransferRoute
    legs: TransferLegRefs
    times: TransferLifecycleTimes
    destination_lot_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class UpdateStockTransferRequest:
    """Patch an initiated transfer (destination and/or initiated_at)."""

    transfer_id: UUID
    destination_bin_id: UUID | None = None
    initiated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CompleteStockTransferRequest:
    """Flip an initiated transfer to completed with both ledger legs."""

    transfer_id: UUID
    completed_at: datetime
    actor_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CancelStockTransferRequest:
    """Flip an initiated transfer to cancelled without writing ledger legs."""

    transfer_id: UUID
    cancelled_at: datetime
    actor_user_id: UUID | None = None


class StockTransferWriter(Protocol):
    """Persist transfer lifecycle changes; caller commits the Unit of Work."""

    def get(
        self,
        *,
        tenant_id: UUID,
        transfer_id: UUID,
    ) -> StockTransferSnapshot: ...

    def list(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
        site_ids: Collection[UUID] | None = None,
    ) -> PageResult[StockTransferSnapshot]:
        """Return one page of transfers ordered by (initiated_at, id)."""

    def initiate(
        self,
        *,
        tenant_id: UUID,
        request: InitiateStockTransferRequest,
    ) -> StockTransferSnapshot: ...

    def update(
        self,
        *,
        tenant_id: UUID,
        request: UpdateStockTransferRequest,
    ) -> StockTransferSnapshot: ...

    def complete(
        self,
        *,
        tenant_id: UUID,
        request: CompleteStockTransferRequest,
    ) -> StockTransferSnapshot: ...

    def cancel(
        self,
        *,
        tenant_id: UUID,
        request: CancelStockTransferRequest,
    ) -> StockTransferSnapshot: ...
