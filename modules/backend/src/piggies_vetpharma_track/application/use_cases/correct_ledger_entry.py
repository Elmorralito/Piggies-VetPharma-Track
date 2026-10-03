"""Correct a ledger entry with a linked full reverse (FR-4.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.ledger_corrector import (
    CorrectLedgerEntryRequest,
    CorrectLedgerEntryResult,
    LedgerCorrector,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import LEDGER_CORRECT


class _TransactionBinLookup(Protocol):
    """Resolve the bin for a ledger transaction id."""

    def bin_id_for_transaction(self, *, tenant_id: UUID, transaction_id: UUID) -> UUID:
        """Return the bin_id for the given transaction."""


@dataclass(frozen=True, slots=True)
class CorrectLedgerEntryCommand:
    """class CorrectLedgerEntryCommand."""

    original_transaction_id: UUID
    occurred_at: datetime
    actor_user_id: UUID | None = None


class CorrectLedgerEntryHandler:
    """Orchestrate FR-4.3 linked correction inside one Unit of Work.

    HTTP callers pass ``authorizer`` + ``txn_bins`` + ``context``. Persistence
    tests may omit the authorizer (trusted path).
    """

    def __init__(
        self,
        *,
        corrector: LedgerCorrector,
        uow: UnitOfWork,
        authorizer: AuthorizeSiteScopedActionHandler | None = None,
        txn_bins: _TransactionBinLookup | None = None,
    ) -> None:
        self._corrector = corrector
        self._uow = uow
        self._authorizer = authorizer
        self._txn_bins = txn_bins

    def handle(
        self,
        *,
        tenant_id: UUID,
        command: CorrectLedgerEntryCommand,
        context: AuthContext | None = None,
    ) -> CorrectLedgerEntryResult:
        """function handle."""
        if self._authorizer is not None:
            if context is None or self._txn_bins is None:
                msg = "AuthContext and txn_bins are required when authorizer is configured"
                raise ValueError(msg)
            bin_id = self._txn_bins.bin_id_for_transaction(
                tenant_id=context.tenant_id,
                transaction_id=command.original_transaction_id,
            )
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=bin_id)),
                LEDGER_CORRECT,
            )
            tenant_id = context.tenant_id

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
