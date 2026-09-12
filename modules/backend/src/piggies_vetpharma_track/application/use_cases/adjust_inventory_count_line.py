"""Post a count-sourced ledger adjustment (FR-6.2 / FR-6.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.inventory_count import (
    AdjustInventoryCountLineRequest,
    AdjustInventoryCountLineResult,
    InventoryCountWriter,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class AdjustInventoryCountLineCommand:
    """Application command: adjust stock from a closed count line variance."""

    count_id: UUID
    line_id: UUID
    reason_code: str
    approved_by_user_id: UUID
    actor_user_id: UUID
    occurred_at: datetime
    corrects_transaction_id: UUID | None = None


class AdjustInventoryCountLineHandler:
    """Orchestrate audited adjustment inside one Unit of Work."""

    def __init__(self, *, writer: InventoryCountWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: AdjustInventoryCountLineCommand,
    ) -> AdjustInventoryCountLineResult:
        try:
            result = self._writer.adjust_line(
                tenant_id=tenant_id,
                request=AdjustInventoryCountLineRequest(
                    count_id=command.count_id,
                    line_id=command.line_id,
                    reason_code=command.reason_code,
                    approved_by_user_id=command.approved_by_user_id,
                    actor_user_id=command.actor_user_id,
                    occurred_at=command.occurred_at,
                    corrects_transaction_id=command.corrects_transaction_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
