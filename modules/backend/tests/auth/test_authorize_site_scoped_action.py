"""Unit tests for AuthorizeSiteScopedActionHandler (live grants)."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import ROLE_APPROVER


class _FakeGrants:
    def __init__(self, grants: tuple[SiteRoleGrant, ...]) -> None:
        self._grants = grants

    def list_for_user(self, *, tenant_id: UUID, user_id: UUID) -> tuple[SiteRoleGrant, ...]:
        return self._grants


class _FakeLocations:
    def __init__(self, site_id: UUID) -> None:
        self._site_id = site_id

    def resolve_site_id(self, *, tenant_id: UUID, location: LocationScopeRef) -> UUID:
        return self._site_id


def test_handler_ignores_jwt_grants_and_uses_repository() -> None:
    site_id = uuid4()
    context = AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="a@example.com",
        role_codes=(ROLE_APPROVER,),
        # Stale JWT still claims the grant:
        site_role_grants=(SiteRoleGrant(role_code=ROLE_APPROVER, site_id=site_id),),
    )
    handler = AuthorizeSiteScopedActionHandler(
        grants=_FakeGrants(()),  # live DB: revoked
        locations=_FakeLocations(site_id),
    )
    with pytest.raises(AuthorizationError):
        handler.assert_approval(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=site_id)),
        )


def test_tenant_admin_may_use_all_site_scoped_actions() -> None:
    from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN

    site_id = uuid4()
    other_site = uuid4()
    context = AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="admin@example.com",
        role_codes=(ROLE_TENANT_ADMIN,),
        site_role_grants=(),
    )
    handler = AuthorizeSiteScopedActionHandler(
        grants=_FakeGrants((SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=site_id),)),
        locations=_FakeLocations(other_site),
    )
    command = AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=other_site))
    assert handler.assert_approval(context, command) == other_site
    assert handler.assert_dispatch(context, command) == other_site
    assert handler.assert_ledger_write(context, command) == other_site
    assert handler.assert_vfd_manage(context, command) == other_site
    handler.assert_any_site_ledger_write(context)
    handler.assert_any_site_vfd_manage(context)
