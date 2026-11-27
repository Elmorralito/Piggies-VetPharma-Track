"""Port: upsert stock-policy inputs (FR-7.1)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class StockPolicySnapshot:  # pylint: disable=too-many-instance-attributes
    """Immutable view of a stock policy with derived reorder point."""

    policy_id: UUID
    item_id: UUID
    bin_id: UUID
    average_daily_demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal
    quantity_uom: str
    is_active: bool
    reorder_point: Decimal


@dataclass(frozen=True, slots=True)
class UpsertStockPolicyRequest:
    """Create or replace policy inputs for one item at one bin."""

    item_id: UUID
    bin_id: UUID
    average_daily_demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal
    quantity_uom: str
    is_active: bool = True


class StockPolicyWriter(Protocol):
    """Persist stock-policy inputs; caller commits the Unit of Work."""

    def upsert(
        self,
        *,
        tenant_id: UUID,
        request: UpsertStockPolicyRequest,
    ) -> StockPolicySnapshot:
        """Insert or update policy inputs for ``(item_id, bin_id)``."""

    def list(
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID | None = None,
        item_id: UUID | None = None,
        site_ids: Collection[UUID] | None = None,
    ) -> tuple[StockPolicySnapshot, ...]:
        """List policies optionally filtered by bin and/or item."""
