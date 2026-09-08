"""Assign a farm/site-scoped role grant (admin / bootstrap)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.site_role_grant_repository import (
    SiteRoleGrantRepository,
    SiteRoleGrantWriter,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import assert_has_role_at_site
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH


@dataclass(frozen=True, slots=True)
class AssignSiteRoleGrantCommand:
    """Grant ``role_code`` to ``user_id`` at ``site_id`` within the caller tenant."""

    user_id: UUID
    role_code: str
    site_id: UUID


class AssignSiteRoleGrantHandler:
    """Require the caller to hold inventory_manager at the target site, then assign."""

    def __init__(
        self,
        *,
        grants: SiteRoleGrantRepository,
        writer: SiteRoleGrantWriter,
    ) -> None:
        self._grants = grants
        self._writer = writer

    def handle(self, context: AuthContext, command: AssignSiteRoleGrantCommand) -> SiteRoleGrant:
        """Fail closed unless the caller can manage roles at ``site_id``."""
        caller_grants = self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        assert_has_role_at_site(
            caller_grants,
            role_code=ROLE_DISPATCH,
            site_id=command.site_id,
        )
        return self._writer.assign(
            tenant_id=context.tenant_id,
            user_id=command.user_id,
            role_code=command.role_code.strip(),
            site_id=command.site_id,
        )
