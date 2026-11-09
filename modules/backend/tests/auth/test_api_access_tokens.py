"""Personal API tokens: hashing, permission gate, create/revoke, and bearer resolution."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from piggies_vetpharma_track.application.ports.api_access_token_repository import (
    ApiAccessTokenRecord,
    NewApiAccessToken,
)
from piggies_vetpharma_track.application.ports.membership_status import MembershipGate
from piggies_vetpharma_track.application.use_cases.manage_api_access_tokens import (
    CreateApiAccessTokenCommand,
    ManageApiAccessTokensHandler,
)
from piggies_vetpharma_track.application.use_cases.resolve_api_access_token import (
    ResolveApiAccessTokenHandler,
)
from piggies_vetpharma_track.domain.identity.api_access_token import (
    MAX_ACTIVE_TOKENS,
    api_token_hash_matches,
    hash_api_access_token,
    is_api_access_token,
    mint_api_access_token,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import has_api_token_permission
from piggies_vetpharma_track.domain.identity.errors import (
    ApiTokenExpiredError,
    ApiTokenLimitError,
    ApiTokenNotFoundError,
    ApiTokenPermissionRevokedError,
    ApiTokenRevokedError,
    AuthorizationError,
    InvalidTokenError,
    MembershipInactiveError,
)
from piggies_vetpharma_track.domain.identity.permissions import API_TOKENS_MANAGE

TENANT = UUID("00000000-0000-0000-0000-0000000000aa")
USER = UUID("00000000-0000-0000-0000-0000000000bb")
SITE = UUID("00000000-0000-0000-0000-0000000000cc")
OTHER = UUID("00000000-0000-0000-0000-0000000000dd")


def _context(*roles: str) -> AuthContext:
    grants = tuple(SiteRoleGrant(role_code=role, site_id=SITE) for role in roles)
    return AuthContext(
        tenant_id=TENANT,
        user_id=USER,
        email="owner@example.test",
        role_codes=roles,
        site_role_grants=grants,
    )


class _Grants:
    def __init__(self, grants: tuple[SiteRoleGrant, ...], stored: dict[str, frozenset[str]] | None = None) -> None:
        self._grants = grants
        self._stored = stored or {}

    def list_for_user(self, *, tenant_id: UUID, user_id: UUID) -> tuple[SiteRoleGrant, ...]:
        assert tenant_id == TENANT
        assert user_id == USER
        return self._grants

    def stored_permissions(self, *, tenant_id: UUID) -> dict[str, frozenset[str]]:
        assert tenant_id == TENANT
        return self._stored


class _Memberships:
    def __init__(self, active: bool = True) -> None:
        self.active = active

    def load(self, *, tenant_id: UUID, user_id: UUID) -> MembershipGate | None:
        return MembershipGate(is_active=self.active, session_idle_timeout_minutes=30)


class _Tokens:
    def __init__(self) -> None:
        self.rows: list[ApiAccessTokenRecord] = []

    def list_for_user(self, *, tenant_id: UUID, user_id: UUID) -> tuple[ApiAccessTokenRecord, ...]:
        return tuple(row for row in self.rows if row.tenant_id == tenant_id and row.user_id == user_id)

    def list_for_tenant(self, *, tenant_id: UUID) -> tuple[ApiAccessTokenRecord, ...]:
        return tuple(row for row in self.rows if row.tenant_id == tenant_id)

    def get(self, *, tenant_id: UUID, token_id: UUID) -> ApiAccessTokenRecord | None:
        for row in self.rows:
            if row.tenant_id == tenant_id and row.id == token_id:
                return row
        return None

    def find_by_hash(self, token_hash: str) -> ApiAccessTokenRecord | None:
        for row in self.rows:
            if row.token_hash == token_hash:
                return row
        return None

    def count_active(self, *, tenant_id: UUID, user_id: UUID, now: datetime) -> int:
        return sum(
            1
            for row in self.list_for_user(tenant_id=tenant_id, user_id=user_id)
            if row.revoked_at is None and row.expires_at > now
        )

    def add(self, token: NewApiAccessToken, *, owner_email: str, owner_display_name: str) -> ApiAccessTokenRecord:
        record = ApiAccessTokenRecord(
            id=token.id,
            tenant_id=token.tenant_id,
            user_id=token.user_id,
            name=token.name,
            token_prefix=token.token_prefix,
            token_hash=token.token_hash,
            created_at=token.created_at,
            expires_at=token.expires_at,
            last_used_at=None,
            revoked_at=None,
            revoked_by_user_id=None,
            owner_email=owner_email,
            owner_display_name=owner_display_name,
        )
        self.rows.append(record)
        return record

    def revoke(
        self,
        *,
        tenant_id: UUID,
        token_id: UUID,
        revoked_at: datetime,
        revoked_by_user_id: UUID,
    ) -> ApiAccessTokenRecord | None:
        current = self.get(tenant_id=tenant_id, token_id=token_id)
        if current is None:
            return None
        if current.revoked_at is None:
            updated = ApiAccessTokenRecord(
                id=current.id,
                tenant_id=current.tenant_id,
                user_id=current.user_id,
                name=current.name,
                token_prefix=current.token_prefix,
                token_hash=current.token_hash,
                created_at=current.created_at,
                expires_at=current.expires_at,
                last_used_at=current.last_used_at,
                revoked_at=revoked_at,
                revoked_by_user_id=revoked_by_user_id,
                owner_email=current.owner_email,
                owner_display_name=current.owner_display_name,
            )
            self.rows = [updated if row.id == current.id else row for row in self.rows]
            return updated
        return current

    def touch_last_used(self, *, tenant_id: UUID, token_id: UUID, used_at: datetime) -> None:
        current = self.get(tenant_id=tenant_id, token_id=token_id)
        assert current is not None
        updated = ApiAccessTokenRecord(
            id=current.id,
            tenant_id=current.tenant_id,
            user_id=current.user_id,
            name=current.name,
            token_prefix=current.token_prefix,
            token_hash=current.token_hash,
            created_at=current.created_at,
            expires_at=current.expires_at,
            last_used_at=used_at,
            revoked_at=current.revoked_at,
            revoked_by_user_id=current.revoked_by_user_id,
            owner_email=current.owner_email,
            owner_display_name=current.owner_display_name,
        )
        self.rows = [updated if row.id == current.id else row for row in self.rows]


def _holder() -> tuple[ManageApiAccessTokensHandler, _Tokens]:
    tokens = _Tokens()
    grants = _Grants(
        (SiteRoleGrant(role_code="integrations", site_id=SITE),),
        {"integrations": frozenset({API_TOKENS_MANAGE})},
    )
    return ManageApiAccessTokensHandler(tokens=tokens, grants=grants), tokens


def test_mint_hashes_and_hides_the_secret() -> None:
    secret, prefix, digest = mint_api_access_token()
    assert is_api_access_token(secret)
    assert secret.startswith(prefix)
    assert digest == hash_api_access_token(secret)
    assert secret not in digest
    assert api_token_hash_matches(digest, digest)
    assert not api_token_hash_matches(None, digest)


def test_permission_follows_live_grants() -> None:
    admin = (SiteRoleGrant(role_code="tenant_admin", site_id=SITE),)
    assert has_api_token_permission(admin, {})
    custom = (SiteRoleGrant(role_code="integrations", site_id=SITE),)
    assert has_api_token_permission(custom, {"integrations": frozenset({API_TOKENS_MANAGE})})
    assert not has_api_token_permission(custom, {})
    assert not has_api_token_permission((SiteRoleGrant(role_code="veterinarian", site_id=SITE),), {})


def test_create_lists_without_the_secret_and_revoke_hides_it_from_resolve() -> None:
    handler, tokens = _holder()
    created = handler.create(_context("integrations"), CreateApiAccessTokenCommand(name="Nightly export"))
    assert created.secret.startswith("vpt_")
    assert created.secret not in repr(handler.list_own(_context("integrations")))
    listed = handler.list_own(_context("integrations"))
    assert listed[0].status == "active"
    assert listed[0].token_prefix == created.secret[:12]

    memberships = _Memberships()
    resolver = ResolveApiAccessTokenHandler(tokens=tokens, grants=handler._grants, memberships=memberships)
    resolved = resolver.handle(created.secret)
    assert resolved.user_id == USER
    assert resolved.email == "owner@example.test"
    assert tokens.rows[0].last_used_at is not None

    revoked = handler.revoke_own(_context("integrations"), created.token.id)
    assert revoked.status == "revoked"
    with pytest.raises(ApiTokenRevokedError):
        resolver.handle(created.secret)


def test_expired_inactive_and_lost_permission_are_rejected() -> None:
    handler, tokens = _holder()
    created = handler.create(_context("integrations"), CreateApiAccessTokenCommand(name="Short", expires_in_days=1))
    tokens.rows[0] = ApiAccessTokenRecord(
        id=tokens.rows[0].id,
        tenant_id=tokens.rows[0].tenant_id,
        user_id=tokens.rows[0].user_id,
        name=tokens.rows[0].name,
        token_prefix=tokens.rows[0].token_prefix,
        token_hash=tokens.rows[0].token_hash,
        created_at=datetime.now(UTC) - timedelta(days=3),
        expires_at=datetime.now(UTC) - timedelta(days=1),
        last_used_at=None,
        revoked_at=None,
        revoked_by_user_id=None,
        owner_email=tokens.rows[0].owner_email,
        owner_display_name="",
    )
    resolver = ResolveApiAccessTokenHandler(tokens=tokens, grants=handler._grants, memberships=_Memberships())
    with pytest.raises(ApiTokenExpiredError):
        resolver.handle(created.secret)

    fresh = handler.create(_context("integrations"), CreateApiAccessTokenCommand(name="Live"))
    inactive = ResolveApiAccessTokenHandler(tokens=tokens, grants=handler._grants, memberships=_Memberships(False))
    with pytest.raises(MembershipInactiveError):
        inactive.handle(fresh.secret)

    bare = _Grants((SiteRoleGrant(role_code="integrations", site_id=SITE),), {})
    lost = ResolveApiAccessTokenHandler(tokens=tokens, grants=bare, memberships=_Memberships())
    with pytest.raises(ApiTokenPermissionRevokedError):
        lost.handle(fresh.secret)


def test_unknown_token_and_missing_permission_and_limit() -> None:
    handler, tokens = _holder()
    resolver = ResolveApiAccessTokenHandler(tokens=tokens, grants=handler._grants, memberships=_Memberships())
    with pytest.raises(InvalidTokenError):
        resolver.handle("vpt_" + "a" * 40)
    denied = ManageApiAccessTokensHandler(
        tokens=_Tokens(),
        grants=_Grants((SiteRoleGrant(role_code="veterinarian", site_id=SITE),), {}),
    )
    with pytest.raises(AuthorizationError):
        denied.create(_context("veterinarian"), CreateApiAccessTokenCommand(name="Nope"))
    for index in range(MAX_ACTIVE_TOKENS):
        handler.create(_context("integrations"), CreateApiAccessTokenCommand(name=f"Token {index}"))
    with pytest.raises(ApiTokenLimitError):
        handler.create(_context("integrations"), CreateApiAccessTokenCommand(name="One more"))
    with pytest.raises(ApiTokenNotFoundError):
        handler.revoke_own(_context("integrations"), uuid4())


def test_admin_lists_and_revokes_but_a_stranger_token_stays_hidden() -> None:
    handler, _tokens = _holder()
    created = handler.create(_context("integrations"), CreateApiAccessTokenCommand(name="Mine"))
    admin_grants = _Grants((SiteRoleGrant(role_code="tenant_admin", site_id=SITE),))
    admin = ManageApiAccessTokensHandler(tokens=handler._tokens, grants=admin_grants)
    assert len(admin.list_tenant(_context("tenant_admin"))) == 1
    revoked = admin.revoke_any(_context("tenant_admin"), created.token.id)
    assert revoked.status == "revoked"
    stranger = ManageApiAccessTokensHandler(
        tokens=handler._tokens,
        grants=_Grants((SiteRoleGrant(role_code="veterinarian", site_id=SITE),)),
    )
    with pytest.raises(AuthorizationError):
        stranger.list_tenant(_context("veterinarian"))
    assert OTHER != USER
