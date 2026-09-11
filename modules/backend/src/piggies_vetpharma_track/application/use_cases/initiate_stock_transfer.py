"""Initiate a stock transfer header with no ledger legs (FR-5.1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.stock_transfer import (
    InitiateStockTransferRequest,
    StockTransferSnapshot,
    StockTransferWriter,
    TransferRoute,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class InitiateStockTransferCommand:
    """Application command: open an initiated transfer."""

    route: TransferRoute
    initiated_at: datetime
    actor_user_id: UUID | None = None


class InitiateStockTransferHandler:
    """Orchestrate initiate inside one Unit of Work."""

    def __init__(self, *, writer: StockTransferWriter, uow: UnitOfWork) -> None:
        self._writer = writer
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: InitiateStockTransferCommand,
    ) -> StockTransferSnapshot:
        try:
            result = self._writer.initiate(
                tenant_id=tenant_id,
                request=InitiateStockTransferRequest(
                    route=command.route,
                    initiated_at=command.initiated_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
