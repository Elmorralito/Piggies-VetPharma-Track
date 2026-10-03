"""List site approvers for count adjustment pickers."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import COUNTS_MANAGE
from piggies_vetpharma_track.domain.identity.roles import ROLE_APPROVER


@dataclass(frozen=True, slots=True)
class CountApproverCandidate:
    """A user who may approve count adjustments at the resolved site."""

    user_id: UUID
    email: str
    display_name: str


@dataclass(frozen=True, slots=True)
class ListCountApproversCommand:
    """Resolve approvers for the site that owns ``bin_id``."""

    bin_id: UUID


class ListCountApproversHandler:
    """Ledger writers may list approvers at the bin's site for the adjust picker."""

    def __init__(
        self,
        *,
        authorizer: AuthorizeSiteScopedActionHandler,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._authorizer = authorizer
        self._grants = grants

    def handle(
        self,
        *,
        context: AuthContext,
        command: ListCountApproversCommand,
    ) -> tuple[CountApproverCandidate, ...]:
        """function handle."""
        site_id = self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(bin_id=command.bin_id)),
            COUNTS_MANAGE,
        )
        rows = self._grants.list_users_with_role_at_site(
            tenant_id=context.tenant_id,
            site_id=site_id,
            role_code=ROLE_APPROVER,
        )
        return tuple(
            CountApproverCandidate(user_id=user_id, email=email, display_name=display_name)
            for user_id, email, display_name in rows
        )
