"""Port for FEFO consumption into the append-only ledger (FR-4.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ConsumeInventoryRequest:
    """Consume a positive quantity of an item from a bin via FEFO."""

    item_id: UUID
    bin_id: UUID
    quantity: Decimal
    quantity_uom: str
    occurred_at: datetime
    actor_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ConsumeInventoryLeg:
    """One negative ledger row produced by FEFO consumption."""

    lot_id: UUID
    input_transaction_id: UUID
    quantity: Decimal  # negative signed quantity


@dataclass(frozen=True, slots=True)
class ConsumeInventoryResult:
    """Identifiers for all consumption legs written in one Unit of Work."""

    legs: tuple[ConsumeInventoryLeg, ...]


class InventoryConsumer(Protocol):
    """Lock lots, allocate FEFO, and append consumption ledger rows."""

    def consume(
        self,
        *,
        tenant_id: UUID,
        request: ConsumeInventoryRequest,
    ) -> ConsumeInventoryResult:
        """Validate and insert; caller commits the surrounding Unit of Work."""
