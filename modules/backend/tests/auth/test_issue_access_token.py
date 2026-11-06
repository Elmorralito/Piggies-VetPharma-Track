"""Unit tests for password proof and session resolution."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.membership_status import MembershipGate
from piggies_vetpharma_track.application.ports.tenant_selection_token import TenantChoice
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettings
from piggies_vetpharma_track.application.ports.user_auth_repository import (
    AuthenticatedUserRecord,
    TenantCredential,
)
from piggies_vetpharma_track.application.use_cases.issue_access_token import (
    IssueAccessTokenCommand,
    IssueAccessTokenHandler,
    PasswordLoginSelection,
)
from piggies_vetpharma_track.application.use_cases.resolve_auth_context import ResolveAuthContextHandler
from piggies_vetpharma_track.application.use_cases.select_external_tenant import (
    SelectExternalTenantCommand,
    SelectExternalTenantHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import (
    InvalidCredentialsError,
    InvalidTokenError,
    MembershipInactiveError,
)
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import JwtAccessTokenService
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import JwtTenantSelectionTokenService
from piggies_vetpharma_track.infrastructure.cache.redis_session_store import NullSessionStore
from piggies_vetpharma_track.infrastructure.config.settings import Settings


class _ActiveMemberships:
    def __init__(self, *, active: bool = True, idle: int = 15) -> None:
        self._active = active
        self._idle = idle

    def load(self, *, tenant_id, user_id):  # noqa: ANN001
        del tenant_id, user_id
        return MembershipGate(is_active=self._active, session_idle_timeout_minutes=self._idle)


class _FakeUsers:
    def __init__(self, records: tuple[TenantCredential, ...]) -> None:
        self._records = records

    def find_by_tenant_slug_and_email(self, *, tenant_slug: str, email: str) -> AuthenticatedUserRecord | None:
        for item in self._records:
            if item.tenant_slug == tenant_slug and item.user.email.lower() == email.lower():
                return item.user
        return None

    def list_credentials_by_email(self, *, email: str) -> tuple[TenantCredential, ...]:
        return tuple(item for item in self._records if item.user.email.lower() == email.lower())


def _settings() -> Settings:
    return Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
        },
    )


class _FakeTenantSettings:
    def get(self, *, tenant_id):  # noqa: ANN001
        return TenantSettings(
            tenant_id=tenant_id,
            allow_access_requests=False,
            pen_bin_hierarchy_enabled=False,
            compliance_module_enabled=True,
            replenishment_module_enabled=True,
            transfers_module_enabled=True,
            ledger_module_enabled=True,
            feed_mill_module_enabled=True,
            consume_module_enabled=True,
            procurement_requests_enabled=True,
            procurement_orders_enabled=True,
            procurement_receive_enabled=True,
            fefo_consume_enabled=True,
            count_variance_tolerance=Decimal("0"),
            count_approver_threshold=None,
            count_stale_days=7,
            tracking_granularity="month",
            tracking_lookback_periods=3,
            tracking_tolerance_mode="percent",
            tracking_tolerance_value=Decimal("25"),
            default_locale="en_US",
            session_idle_timeout_minutes=15,
        )


def _resolve(
    tokens: JwtAccessTokenService | None = None,
    *,
    memberships: _ActiveMemberships | None = None,
) -> ResolveAuthContextHandler:
    return ResolveAuthContextHandler(
        tokens=tokens or _token_service(),
        sessions=NullSessionStore(),
        memberships=memberships or _ActiveMemberships(),
    )


def _select_handler(*, identities, users) -> SelectExternalTenantHandler:  # noqa: ANN001
    return SelectExternalTenantHandler(
        identities=identities,
        users=users,
        tokens=_token_service(),
        selection_tokens=JwtTenantSelectionTokenService(_settings()),
        settings=_FakeTenantSettings(),  # type: ignore[arg-type]
        sessions=NullSessionStore(),
        jwt_expire_minutes=30,
        session_max_concurrent=5,
    )


def _token_service() -> JwtAccessTokenService:
    return JwtAccessTokenService(_settings())


def _record(*, email: str = "manager@example.com", active: bool = True, password_hash: str) -> TenantCredential:
    return TenantCredential(
        user=AuthenticatedUserRecord(
            tenant_id=uuid4(),
            user_id=uuid4(),
            email=email,
            password_hash=password_hash,
            role_codes=("inventory_manager",),
            site_role_grants=(SiteRoleGrant(role_code="inventory_manager", site_id=uuid4()),),
            is_tenant_active=active,
        ),
        tenant_slug="acme-farm",
        tenant_name="Acme Farm",
    )


def _handler(records: tuple[TenantCredential, ...]) -> IssueAccessTokenHandler:
    return IssueAccessTokenHandler(
        users=_FakeUsers(records),
        passwords=Argon2PasswordHasher(),
        selection_tokens=JwtTenantSelectionTokenService(_settings()),
    )


def test_password_proof_returns_a_choice_and_not_a_session() -> None:
    hasher = Argon2PasswordHasher()
    credential = _record(password_hash=hasher.hash("correct-horse-battery"))
    credential = TenantCredential(
        user=AuthenticatedUserRecord(
            tenant_id=credential.user.tenant_id,
            user_id=credential.user.user_id,
            email=credential.user.email,
            password_hash=credential.user.password_hash,
            role_codes=credential.user.role_codes,
            site_role_grants=credential.user.site_role_grants,
            is_tenant_active=True,
        ),
        tenant_slug="acme-farm",
        tenant_name="Acme Farm",
    )
    selection = _handler((credential,)).handle(
        IssueAccessTokenCommand(email="manager@example.com", password="correct-horse-battery"),
    )
    assert isinstance(selection, PasswordLoginSelection)
    assert selection.tenants == (TenantChoice(slug="acme-farm", name="Acme Farm", user_id=credential.user.user_id),)
    with pytest.raises(InvalidTokenError):
        _resolve().handle(selection.selection_token)


def test_two_matching_tenants_are_both_on_the_ticket() -> None:
    hasher = Argon2PasswordHasher()
    password_hash = hasher.hash("correct-horse-battery")
    first = _record(password_hash=password_hash)
    second = _record(password_hash=password_hash)
    second = TenantCredential(user=second.user, tenant_slug="other-farm", tenant_name="Other Farm")
    selection = _handler((first, second)).handle(
        IssueAccessTokenCommand(email="Manager@Example.com", password="correct-horse-battery"),
    )
    assert {item.slug for item in selection.tenants} == {"acme-farm", "other-farm"}


@pytest.mark.parametrize(
    "records_kind",
    ["wrong-password", "unknown-email", "inactive", "missing"],
)
def test_password_failures_are_uniform(records_kind: str) -> None:
    hasher = Argon2PasswordHasher()
    password_hash = hasher.hash("correct-horse-battery")
    email = "missing@example.com" if records_kind == "unknown-email" else "manager@example.com"
    password = "wrong" if records_kind == "wrong-password" else "correct-horse-battery"
    records: tuple[TenantCredential, ...] = ()
    if records_kind != "missing":
        records = (_record(password_hash=password_hash, active=records_kind != "inactive"),)
    with pytest.raises(InvalidCredentialsError) as caught:
        _handler(records).handle(IssueAccessTokenCommand(email=email, password=password))
    assert str(caught.value) == "Invalid credentials"


def test_selecting_the_password_tenant_issues_the_session() -> None:
    hasher = Argon2PasswordHasher()
    credential = _record(password_hash=hasher.hash("correct-horse-battery"))
    users = _FakeUsers((credential,))
    selection = IssueAccessTokenHandler(
        users=users,
        passwords=hasher,
        selection_tokens=JwtTenantSelectionTokenService(_settings()),
    ).handle(IssueAccessTokenCommand(email="manager@example.com", password="correct-horse-battery"))

    class _Identities:
        def find_by_tenant_slug_and_email(self, *, tenant_slug: str, email: str) -> AuthenticatedUserRecord | None:
            return users.find_by_tenant_slug_and_email(tenant_slug=tenant_slug, email=email)

        def list_bound_accounts(self, **_kwargs: object) -> tuple[object, ...]:
            return ()

        def list_email_accounts(self, **_kwargs: object) -> tuple[object, ...]:
            return ()

        def user_provider_subject(self, **_kwargs: object) -> None:
            return None

        def link(self, _identity: object) -> None:
            raise AssertionError("password choice must not link a provider")

    class _Users:
        def adopt_idp_display_name(self, **_kwargs: object) -> bool:
            return False

    issued = _select_handler(identities=_Identities(), users=_Users()).handle(
        SelectExternalTenantCommand(selection_token=selection.selection_token, tenant_slug="acme-farm"),
    )
    assert issued.context.user_id == credential.user.user_id
    assert issued.context.tenant_id == credential.user.tenant_id


def test_resolve_auth_context_rejects_missing_token() -> None:
    with pytest.raises(InvalidTokenError):
        _resolve().handle(None)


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
    issued = tokens.issue(context, idle_timeout_minutes=15)
    assert _resolve(tokens).handle(issued.access_token) == context


def test_resolve_auth_context_rejects_inactive_membership() -> None:
    tokens = _token_service()
    context = AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="gone@example.com",
        role_codes=("approver",),
        site_role_grants=(),
    )
    issued = tokens.issue(context, idle_timeout_minutes=15)
    with pytest.raises(MembershipInactiveError):
        _resolve(tokens, memberships=_ActiveMemberships(active=False)).handle(issued.access_token)
