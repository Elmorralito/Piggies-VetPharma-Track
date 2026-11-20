"""List recent audited corrections for the ledger corrections module."""

from __future__ import annotations

from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.correction_audit_query import (
    CorrectionAuditHit,
    CorrectionAuditListQuery,
    CorrectionAuditQuery,
)
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import LEDGER_CORRECT


@dataclass(frozen=True, slots=True)
class ListCorrectionAuditsCommand:
    limit: int = 50


class ListCorrectionAuditsHandler:
    def __init__(
        self,
        *,
        query: CorrectionAuditQuery,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._query = query
        self._authorizer = authorizer

    def handle(
        self,
        context: AuthContext,
        command: ListCorrectionAuditsCommand,
    ) -> tuple[CorrectionAuditHit, ...]:
        site_ids = self._authorizer.sites_with_any_permission(context, (LEDGER_CORRECT,))
        if site_ids is not None and not site_ids:
            return ()

        return self._query.list_recent(
            tenant_id=context.tenant_id,
            query=CorrectionAuditListQuery(site_ids=site_ids, limit=command.limit),
        )
