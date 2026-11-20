"""Search ledger transactions for linked-correction picking."""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.ledger_transaction_query import (
    LedgerTransactionHit,
    LedgerTransactionQuery,
    LedgerTransactionSearchQuery,
)
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import LEDGER_CORRECT


@dataclass(frozen=True, slots=True)
class SearchLedgerTransactionsCommand:
    """Free-text ledger search scoped to sites the caller can correct."""

    q: str
    limit: int = 20


class SearchLedgerTransactionsHandler:
    """Authorize by ``ledger.correct``, then query matching ledger rows."""

    def __init__(
        self,
        *,
        ledger: LedgerTransactionQuery,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._ledger = ledger
        self._authorizer = authorizer

    def handle(
        self,
        context: AuthContext,
        command: SearchLedgerTransactionsCommand,
    ) -> tuple[LedgerTransactionHit, ...]:
        """function handle."""
        q = command.q.strip()
        if len(q) < 1:
            return ()

        site_ids = self._authorizer.sites_with_any_permission(context, (LEDGER_CORRECT,))
        if site_ids is not None and not site_ids:
            return ()

        hits = self._ledger.search(
            tenant_id=context.tenant_id,
            query=LedgerTransactionSearchQuery(
                q=q,
                site_ids=site_ids,
                limit=command.limit,
            ),
        )
        return tuple(hits)
