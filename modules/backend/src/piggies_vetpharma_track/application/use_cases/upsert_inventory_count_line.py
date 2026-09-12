"""Upsert a counted quantity on an open inventory count (FR-6.1 / FR-6.3)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    InventoryCountSnapshot,
    InventoryCountWriter,
    UpsertInventoryCountLineRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class UpsertInventoryCountLineCommand:
    """Application command: set counted qty for an item on an open count."""

    count_id: UUID
    item_id: UUID
    counted_qty: Decimal
    quantity_uom: str


class UpsertInventoryCountLineHandler:
    """Orchestrate line upsert inside one Unit of Work."""

    def __init__(self, *, writer: InventoryCountWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: UpsertInventoryCountLineCommand,
    ) -> InventoryCountSnapshot:
        try:
            result = self._writer.upsert_line(
                tenant_id=tenant_id,
                request=UpsertInventoryCountLineRequest(
                    count_id=command.count_id,
                    item_id=command.item_id,
                    counted_qty=command.counted_qty,
                    quantity_uom=command.quantity_uom,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
