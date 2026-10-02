"""Search ledger transactions for linked-correction picking."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.ledger_transaction_query import (
    LedgerTransactionHit,
    LedgerTransactionQuery,
    LedgerTransactionSearchQuery,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.roles import ROLE_LEDGER_WRITER, ROLE_TENANT_ADMIN


@dataclass(frozen=True, slots=True)
class SearchLedgerTransactionsCommand:
    """Free-text ledger search scoped to sites the caller can write."""

    q: str
    limit: int = 20


class SearchLedgerTransactionsHandler:
    """Authorize by live grants, then query matching ledger rows."""

    def __init__(
        self,
        *,
        ledger: LedgerTransactionQuery,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._ledger = ledger
        self._grants = grants

    def handle(
        self,
        context: AuthContext,
        command: SearchLedgerTransactionsCommand,
    ) -> tuple[LedgerTransactionHit, ...]:
        """function handle."""
        q = command.q.strip()
        if len(q) < 1:
            return ()

        live = self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        site_ids: tuple[UUID, ...] | None
        if has_tenant_admin(live):
            site_ids = None
        else:
            site_ids = tuple(
                sorted({grant.site_id for grant in live if grant.role_code in {ROLE_LEDGER_WRITER, ROLE_TENANT_ADMIN}})
            )
            if not site_ids:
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
