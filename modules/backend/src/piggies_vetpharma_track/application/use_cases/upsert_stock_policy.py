"""Upsert stock-policy inputs and return derived reorder point (FR-7.1)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.stock_policy import (
    StockPolicySnapshot,
    StockPolicyWriter,
    UpsertStockPolicyRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class UpsertStockPolicyCommand:
    """Application command for stock-policy upsert."""

    item_id: UUID
    bin_id: UUID
    average_daily_demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal
    quantity_uom: str
    is_active: bool = True


class UpsertStockPolicyHandler:
    """Orchestrate stock-policy upsert inside one Unit of Work."""

    def __init__(self, *, writer: StockPolicyWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(self, *, tenant_id: UUID, command: UpsertStockPolicyCommand) -> StockPolicySnapshot:
        try:
            result = self._writer.upsert(
                tenant_id=tenant_id,
                request=UpsertStockPolicyRequest(
                    item_id=command.item_id,
                    bin_id=command.bin_id,
                    average_daily_demand=command.average_daily_demand,
                    lead_time_days=command.lead_time_days,
                    safety_stock=command.safety_stock,
                    quantity_uom=command.quantity_uom,
                    is_active=command.is_active,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
