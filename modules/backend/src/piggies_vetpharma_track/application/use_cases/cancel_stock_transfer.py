"""Cancel an initiated stock transfer without ledger writes (FR-5.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.stock_transfer import (
    CancelStockTransferRequest,
    StockTransferSnapshot,
    StockTransferWriter,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class CancelStockTransferCommand:
    """Application command: cancel an initiated transfer."""

    transfer_id: UUID
    cancelled_at: datetime
    actor_user_id: UUID | None = None


class CancelStockTransferHandler:
    """Orchestrate cancel inside one Unit of Work."""

    def __init__(self, *, writer: StockTransferWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: CancelStockTransferCommand,
    ) -> StockTransferSnapshot:
        try:
            result = self._writer.cancel(
                tenant_id=tenant_id,
                request=CancelStockTransferRequest(
                    transfer_id=command.transfer_id,
                    cancelled_at=command.cancelled_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
