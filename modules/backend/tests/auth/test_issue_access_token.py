"""Unit tests for IssueAccessTokenHandler with in-memory fakes."""

from __future__ import annotations

from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.user_auth_repository import AuthenticatedUserRecord
from piggies_vetpharma_track.application.use_cases.issue_access_token import (
    IssueAccessTokenCommand,
    IssueAccessTokenHandler,
)
from piggies_vetpharma_track.application.use_cases.resolve_auth_context import ResolveAuthContextHandler
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, IssuedAccessToken, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import InvalidCredentialsError, InvalidTokenError
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import JwtAccessTokenService
from piggies_vetpharma_track.infrastructure.config.settings import Settings


class _FakeUsers:
    def __init__(self, record: AuthenticatedUserRecord | None) -> None:
        self._record = record

    def find_by_tenant_slug_and_email(
        self,
        *,
        tenant_slug: str,
        email: str,
    ) -> AuthenticatedUserRecord | None:
        if self._record is None:
            return None
        if tenant_slug != "acme-farm" or email.lower() != self._record.email.lower():
            return None
        return self._record


def _token_service() -> JwtAccessTokenService:
    return JwtAccessTokenService(
        Settings.model_validate(
            {
                "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
                "jwt_issuer": "piggies-vetpharma-track-test",
            },
        ),
    )


def test_issue_access_token_succeeds_for_valid_credentials() -> None:
    hasher = Argon2PasswordHasher()
    password_hash = hasher.hash("correct-horse-battery")
    tenant_id = uuid4()
    user_id = uuid4()
    site_id = uuid4()
    record = AuthenticatedUserRecord(
        tenant_id=tenant_id,
        user_id=user_id,
        email="manager@example.com",
        password_hash=password_hash,
        role_codes=("inventory_manager",),
        site_role_grants=(SiteRoleGrant(role_code="inventory_manager", site_id=site_id),),
        is_tenant_active=True,
    )
    handler = IssueAccessTokenHandler(
        users=_FakeUsers(record),
        passwords=hasher,
        tokens=_token_service(),
    )

    issued = handler.handle(
        IssueAccessTokenCommand(
            tenant_slug="acme-farm",
            email="manager@example.com",
            password="correct-horse-battery",
        ),
    )

    assert isinstance(issued, IssuedAccessToken)
    assert issued.context.tenant_id == tenant_id
    assert issued.context.user_id == user_id
    assert issued.context.role_codes == ("inventory_manager",)
    assert issued.context.site_role_grants == (SiteRoleGrant(role_code="inventory_manager", site_id=site_id),)


@pytest.mark.parametrize(
    ("tenant_slug", "email", "password", "record"),
    [
        ("acme-farm", "manager@example.com", "wrong", "present"),
        ("acme-farm", "missing@example.com", "correct-horse-battery", "present"),
        ("other-farm", "manager@example.com", "correct-horse-battery", "present"),
        ("acme-farm", "manager@example.com", "correct-horse-battery", "inactive"),
        ("acme-farm", "manager@example.com", "correct-horse-battery", "missing"),
    ],
)
def test_issue_access_token_rejects_bad_credentials_uniformly(
    tenant_slug: str,
    email: str,
    password: str,
    record: str,
) -> None:
    hasher = Argon2PasswordHasher()
    password_hash = hasher.hash("correct-horse-battery")
    base = AuthenticatedUserRecord(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="manager@example.com",
        password_hash=password_hash,
        role_codes=("inventory_manager",),
        site_role_grants=(SiteRoleGrant(role_code="inventory_manager", site_id=uuid4()),),
        is_tenant_active=record != "inactive",
    )
    users = _FakeUsers(None if record == "missing" else base)
    handler = IssueAccessTokenHandler(users=users, passwords=hasher, tokens=_token_service())

    with pytest.raises(InvalidCredentialsError):
        handler.handle(
            IssueAccessTokenCommand(tenant_slug=tenant_slug, email=email, password=password),
        )


def test_resolve_auth_context_rejects_missing_token() -> None:
    handler = ResolveAuthContextHandler(tokens=_token_service())
    with pytest.raises(InvalidTokenError):
        handler.handle(None)


def test_resolve_auth_context_returns_claims() -> None:
    tokens = _token_service()
    site_id = uuid4()
    context = AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="a@example.com",
        role_codes=("approver",),
        site_role_grants=(SiteRoleGrant(role_code="approver", site_id=site_id),),
    )
    issued = tokens.issue(context)
    handler = ResolveAuthContextHandler(tokens=tokens)
    assert handler.handle(issued.access_token) == context
