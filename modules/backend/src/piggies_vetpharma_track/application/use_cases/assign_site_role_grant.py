"""Assign a farm/site-scoped role grant (admin / bootstrap)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.site_role_grant_repository import (
    SiteRoleGrantRepository,
    SiteRoleGrantWriter,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import (
    assert_has_role_at_site,
    has_permission_at_site,
    has_role_at_site,
    has_tenant_admin,
)
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import (
    API_TOKENS_MANAGE,
    API_TOKENS_READ,
    API_TOKENS_WRITE,
    GRANTS_ASSIGN,
    GRANTS_READ,
    GRANTS_WRITE,
    INSIGHTS_CONFIGURE,
    INSIGHTS_COST_VIEW,
    INSIGHTS_EXPORT,
    INSIGHTS_SCOPE_ASSIGN,
    INSIGHTS_VIEW,
    expand_permissions,
    permissions_for_role,
)
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH, ROLE_TENANT_ADMIN

_PRIVILEGED_ESCALATION_CODES: frozenset[str] = frozenset(
    {
        INSIGHTS_VIEW,
        INSIGHTS_COST_VIEW,
        INSIGHTS_CONFIGURE,
        INSIGHTS_SCOPE_ASSIGN,
        INSIGHTS_EXPORT,
        API_TOKENS_READ,
        API_TOKENS_WRITE,
        API_TOKENS_MANAGE,
        GRANTS_READ,
        GRANTS_WRITE,
        GRANTS_ASSIGN,
    }
)


@dataclass(frozen=True, slots=True)
class AssignSiteRoleGrantCommand:
    """Grant ``role_code`` to ``user_id`` at ``site_id`` within the caller tenant."""

    user_id: UUID
    role_code: str
    site_id: UUID


class AssignSiteRoleGrantHandler:
    """Assign roles when the caller is tenant_admin or inventory_manager at the site.

    Only tenant_admin may grant ``tenant_admin``, except first-admin bootstrap:
    when the tenant has no tenant_admin yet, an inventory_manager at the target
    site may assign the first one.
    """

    def __init__(
        self,
        *,
        grants: SiteRoleGrantRepository,
        writer: SiteRoleGrantWriter,
    ) -> None:
        self._grants = grants
        self._writer = writer

    def handle(self, context: AuthContext, command: AssignSiteRoleGrantCommand) -> SiteRoleGrant:
        """Fail closed unless the caller can manage the requested role assignment."""
        caller_grants = self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        role_code = command.role_code.strip()
        caller_is_admin = has_tenant_admin(caller_grants)

        if role_code == ROLE_TENANT_ADMIN:
            if caller_is_admin:
                pass
            elif not self._grants.tenant_has_admin(tenant_id=context.tenant_id) and has_role_at_site(
                caller_grants,
                role_code=ROLE_DISPATCH,
                site_id=command.site_id,
            ):
                # First-admin bootstrap: inventory_manager at site may create the
                # initial tenant_admin grant when none exist yet.
                pass
            else:
                raise AuthorizationError(
                    message="Only tenant administrators may assign tenant_admin",
                    details={"role_code": ROLE_TENANT_ADMIN},
                )
        elif not caller_is_admin:
            if command.user_id == context.user_id:
                raise AuthorizationError(
                    message="Only tenant administrators may assign roles to themselves",
                    details={"user_id": str(command.user_id), "role_code": role_code},
                )
            stored = {}
            loader = getattr(self._grants, "stored_permissions", None)
            if loader is not None:
                stored = loader(tenant_id=context.tenant_id)
            if not has_role_at_site(
                caller_grants,
                role_code=ROLE_DISPATCH,
                site_id=command.site_id,
            ) and not has_permission_at_site(
                caller_grants,
                permission=GRANTS_ASSIGN,
                site_id=command.site_id,
                stored=stored,
            ):
                assert_has_role_at_site(
                    caller_grants,
                    role_code=ROLE_DISPATCH,
                    site_id=command.site_id,
                )
            target_permissions = expand_permissions(permissions_for_role(role_code, stored))
            privileged = target_permissions & _PRIVILEGED_ESCALATION_CODES
            if any(
                not has_permission_at_site(
                    caller_grants,
                    permission=perm,
                    site_id=command.site_id,
                    stored=stored,
                )
                for perm in privileged
            ):
                raise AuthorizationError(
                    message="Only tenant administrators may assign elevated capabilities",
                    details={"role_code": role_code},
                )

        return self._writer.assign(
            tenant_id=context.tenant_id,
            user_id=command.user_id,
            role_code=role_code,
            site_id=command.site_id,
        )
