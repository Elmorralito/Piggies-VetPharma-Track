"""Correct a ledger entry with a linked full reverse (FR-4.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.ledger_corrector import (
    CorrectLedgerEntryRequest,
    CorrectLedgerEntryResult,
    LedgerCorrector,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class CorrectLedgerEntryCommand:
    original_transaction_id: UUID
    occurred_at: datetime
    actor_user_id: UUID | None = None


class CorrectLedgerEntryHandler:
    """Orchestrate FR-4.3 linked correction inside one Unit of Work."""

    def __init__(
        self,
        *,
        corrector: LedgerCorrector,
        uow: UnitOfWork,
    ) -> None:
        self._corrector = corrector
        self._uow = uow

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: CorrectLedgerEntryCommand,
    ) -> CorrectLedgerEntryResult:
        try:
            result = self._corrector.correct(
                tenant_id=tenant_id,
                request=CorrectLedgerEntryRequest(
                    original_transaction_id=command.original_transaction_id,
                    occurred_at=command.occurred_at,
                    actor_user_id=command.actor_user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
