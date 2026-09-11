"""Complete a stock transfer atomically with both ledger legs (FR-5.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.stock_transfer import (
    CompleteStockTransferRequest,
    StockTransferSnapshot,
    StockTransferWriter,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class CompleteStockTransferCommand:
    """Application command: complete an initiated transfer."""

    transfer_id: UUID
    completed_at: datetime
    actor_user_id: UUID | None = None


class CompleteStockTransferHandler:
    """Orchestrate complete inside one Unit of Work (both legs + status)."""

    def __init__(self, *, writer: StockTransferWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: CompleteStockTransferCommand,
    ) -> StockTransferSnapshot:
        try:
            result = self._writer.complete(
                tenant_id=tenant_id,
                request=CompleteStockTransferRequest(
                    transfer_id=command.transfer_id,
                    completed_at=command.completed_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
