"""Security hardening unit tests: logout revocation, live admin grants, XFF client key."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from starlette.requests import Request

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN
from piggies_vetpharma_track.presentation.api.ai_throttle import client_key
from piggies_vetpharma_track.presentation.api.routers.auth import logout


class _FakeGrantRepo:
    def __init__(self, live: tuple[SiteRoleGrant, ...]) -> None:
        self._live = live

    def list_for_user(self, *, tenant_id: UUID, user_id: UUID) -> tuple[SiteRoleGrant, ...]:
        del tenant_id, user_id
        return self._live


class _FakeLocations:
    def resolve_site_id(self, *, tenant_id: UUID, location: LocationScopeRef) -> UUID:
        del tenant_id, location
        return uuid4()


class _FakeSessionStore:
    def __init__(self) -> None:
        self.revoked: list[tuple[UUID, UUID, UUID]] = []

    def revoke_session(self, *, tenant_id: UUID, user_id: UUID, jti: UUID) -> None:
        self.revoked.append((tenant_id, user_id, jti))


def _request_with_xff(xff: str | None, client_host: str = "10.0.0.5") -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/token",
        "headers": headers,
        "client": (client_host, 12345),
    }
    return Request(scope)


def test_client_key_uses_rightmost_untrusted_xff_hop() -> None:
    req = _request_with_xff("198.51.100.1, 203.0.113.9")
    assert client_key(req) == "203.0.113.9"
    assert client_key(_request_with_xff(None, "10.0.0.7")) == "10.0.0.7"


def test_live_tenant_admin_rejects_stale_jwt_claim() -> None:
    stale_ctx = AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="revoked-admin@example.com",
        role_codes=(ROLE_TENANT_ADMIN,),
        site_role_grants=(SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=None),),
        jti=uuid4(),
    )
    authorizer = AuthorizeSiteScopedActionHandler(
        grants=_FakeGrantRepo(live=()),  # type: ignore[arg-type]
        locations=_FakeLocations(),  # type: ignore[arg-type]
    )
    assert authorizer.is_tenant_admin(stale_ctx) is False
    with pytest.raises(AuthorizationError):
        authorizer.assert_tenant_admin(stale_ctx)


def test_logout_revokes_current_session_jti() -> None:
    tenant_id, user_id, jti = uuid4(), uuid4(), uuid4()
    ctx = AuthContext(
        tenant_id=tenant_id,
        user_id=user_id,
        email="user@example.com",
        role_codes=(),
        site_role_grants=(),
        jti=jti,
    )
    store = _FakeSessionStore()
    resp = logout(context=ctx, sessions=store)  # type: ignore[arg-type]
    assert resp.status_code == 204
    assert store.revoked == [(tenant_id, user_id, jti)]
