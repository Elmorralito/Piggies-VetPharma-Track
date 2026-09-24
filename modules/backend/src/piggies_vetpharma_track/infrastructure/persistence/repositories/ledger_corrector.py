"""SQLAlchemy adapter: linked ledger corrections (FR-4.3)."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.ledger_corrector import (
    CorrectLedgerEntryRequest,
    CorrectLedgerEntryResult,
)
from piggies_vetpharma_track.domain.ledger import (
    MOVEMENT_TYPE_ADJUSTMENT,
    assert_linked_correction,
    assert_signed_quantity_for_movement,
)
from piggies_vetpharma_track.domain.ledger.errors import (
    LedgerAlreadyCorrectedError,
    LedgerDomainError,
)
from piggies_vetpharma_track.infrastructure.persistence.lot_locks import lock_inventory_lots_fefo
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction


class LedgerTransactionNotFoundError(LedgerDomainError):
    """Original transaction is missing in the tenant."""

    error_code = "LEDGER_TRANSACTION_NOT_FOUND"

    def __init__(self, message: str = "Ledger transaction not found") -> None:
        super().__init__(message)


class SqlAlchemyLedgerCorrector:
    """Insert a full reverse adjustment linked via ``corrects_transaction_id``.

    Corrections always use ``adjustment`` so stock-in/out type CHECKs remain
    intact while the signed quantity fully negates the original row.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def correct(
        self,
        *,
        tenant_id: UUID,
        request: CorrectLedgerEntryRequest,
    ) -> CorrectLedgerEntryResult:
        """function correct."""
        original = self._session.execute(
            select(InputTransaction).where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.id == request.original_transaction_id,
            )
        ).scalar_one_or_none()
        if original is None:
            raise LedgerTransactionNotFoundError()

        existing_id = self._session.execute(
            select(InputTransaction.id).where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.corrects_transaction_id == original.id,
                InputTransaction.source_count_line_id.is_(None),
            )
        ).scalar_one_or_none()
        if existing_id is not None:
            raise LedgerAlreadyCorrectedError(
                details={
                    "original_transaction_id": str(original.id),
                    "correction_transaction_id": str(existing_id),
                },
            )

        offset_quantity = -original.quantity
        assert_linked_correction(
            corrects_transaction_id=original.id,
            original_quantity=original.quantity,
            offset_quantity=offset_quantity,
        )
        assert_signed_quantity_for_movement(
            movement_type=MOVEMENT_TYPE_ADJUSTMENT,
            quantity=offset_quantity,
        )

        if original.lot_id is not None:
            locked = lock_inventory_lots_fefo(
                self._session,
                tenant_id=tenant_id,
                lot_ids=[original.lot_id],
            )
            if not locked:
                raise LedgerDomainError(
                    message="Correction target lot not found",
                    details={"lot_id": str(original.lot_id)},
                )

        correction_id = uuid.uuid4()
        self._session.add(
            InputTransaction(
                tenant_id=tenant_id,
                id=correction_id,
                item_id=original.item_id,
                bin_id=original.bin_id,
                lot_id=original.lot_id,
                movement_type=MOVEMENT_TYPE_ADJUSTMENT,
                quantity=offset_quantity,
                quantity_uom=original.quantity_uom,
                unit_cost=original.unit_cost,
                currency=original.currency,
                occurred_at=request.occurred_at,
                actor_user_id=request.actor_user_id or original.actor_user_id,
                corrects_transaction_id=original.id,
                vfd_id=original.vfd_id,
                vfd_version=original.vfd_version,
                animal_group_id=original.animal_group_id,
            )
        )
        try:
            self._session.flush()
        except IntegrityError as exc:
            if "uq_input_txn_tenant_id_corrects_transaction_id" not in str(exc.orig or exc):
                raise
            raise LedgerAlreadyCorrectedError(
                details={"original_transaction_id": str(original.id)},
            ) from exc
        return CorrectLedgerEntryResult(
            correction_transaction_id=correction_id,
            original_transaction_id=original.id,
            quantity=offset_quantity,
        )
