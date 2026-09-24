"""Look up ledger transaction location for site-scoped authorization."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_corrector import (
    LedgerTransactionNotFoundError,
)


class SqlAlchemyTransactionBinLookup:
    """Resolve ``bin_id`` for an in-tenant ledger transaction (authZ preflight)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def bin_id_for_transaction(self, *, tenant_id: UUID, transaction_id: UUID) -> UUID:
        """function bin_id_for_transaction."""
        bin_id = self._session.execute(
            select(InputTransaction.bin_id).where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.id == transaction_id,
            )
        ).scalar_one_or_none()
        if bin_id is None:
            raise LedgerTransactionNotFoundError()
        return bin_id
