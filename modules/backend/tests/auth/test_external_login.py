"""Social login rules: token checks, linking policy, and fail-closed provider config."""

from __future__ import annotations

import json
import time
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from pydantic import ValidationError

from piggies_vetpharma_track.application.ports.external_identity_repository import (
    BoundExternalAccount,
    EmailAccount,
    ExternalIdentityConflictError,
    NewExternalIdentity,
)
from piggies_vetpharma_track.application.ports.oauth_client import (
    OAuthClientConfig,
    OAuthVerificationError,
    RedeemOAuthCodeCommand,
    VerifiedExternalIdentity,
)
from piggies_vetpharma_track.application.ports.user_auth_repository import AuthenticatedUserRecord
from piggies_vetpharma_track.application.use_cases.complete_external_login import (
    CompleteExternalLoginCommand,
    CompleteExternalLoginHandler,
    ExternalLoginSelection,
)
from piggies_vetpharma_track.application.use_cases.resolve_auth_context import ResolveAuthContextHandler
from piggies_vetpharma_track.application.use_cases.select_external_tenant import (
    SelectExternalTenantCommand,
    SelectExternalTenantHandler,
)
from piggies_vetpharma_track.application.use_cases.start_external_login import (
    StartExternalLoginCommand,
    StartExternalLoginHandler,
)
from piggies_vetpharma_track.domain.identity.errors import (
    ExternalLoginRejectedError,
    InvalidTokenError,
    OAuthProviderDisabledError,
)
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import JwtAccessTokenService
from piggies_vetpharma_track.infrastructure.auth.oauth_flow import (
    HttpxOAuthIdentityVerifier,
    ProviderAuthorizationUrlBuilder,
    select_github_primary_email,
    verify_google_id_token,
)
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import JwtTenantSelectionTokenService
from piggies_vetpharma_track.infrastructure.config.settings import Settings

REDIRECT = "http://127.0.0.1:3000/api/auth/oauth/google/callback"
GITHUB_REDIRECT = "http://127.0.0.1:3000/api/auth/oauth/github/callback"
STATE = "s" * 43
NONCE = "n" * 43
CHALLENGE = "c" * 43
VERIFIER = "v" * 43
CLIENT_SECRET = "google-test-client-secret"


def _google_config() -> OAuthClientConfig:
    return OAuthClientConfig(
        provider="google",
        client_id="google-client",
        client_secret=CLIENT_SECRET,
        redirect_uris=(REDIRECT,),
        issuer="https://accounts.google.com",
    )


def _user(*, email: str = "lead@example.com", active: bool = True) -> AuthenticatedUserRecord:
    return AuthenticatedUserRecord(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email=email,
        password_hash="argon2-hash-unchanged",
        role_codes=("inventory_manager",),
        site_role_grants=(),
        is_tenant_active=active,
    )


class FakeIdentities:
    """In-memory binding store for the use case."""

    def __init__(
        self,
        *,
        by_email: AuthenticatedUserRecord | None = None,
        by_subject: AuthenticatedUserRecord | None = None,
        existing_subject: str | None = None,
        conflict: bool = False,
    ) -> None:
        self.by_email = by_email
        self.by_subject = by_subject
        self.bound_slug = "north-barn"
        self.bound_name = "North Barn"
        self.email_slug = "north-barn"
        self.email_name = "North Barn"
        self.extra_bound: list[BoundExternalAccount] = []
        self.extra_email: list[EmailAccount] = []
        self.existing_subject = existing_subject
        self.conflict = conflict
        self.linked: list[NewExternalIdentity] = []

    def find_by_tenant_slug_and_email(self, *, tenant_slug: str, email: str) -> AuthenticatedUserRecord | None:
        for account in self.list_email_accounts(email=email, provider="google"):
            if account.tenant_slug == tenant_slug:
                return account.user
        if (
            self.by_subject is not None
            and self.bound_slug == tenant_slug
            and self.by_subject.email.lower() == email.lower()
        ):
            return self.by_subject
        return None

    def list_email_accounts(self, *, email: str, provider: str) -> tuple[EmailAccount, ...]:
        del provider
        found: list[EmailAccount] = []
        if self.by_email is not None and self.by_email.email.lower() == email.lower():
            found.append(
                EmailAccount(
                    user=self.by_email,
                    tenant_slug=self.email_slug,
                    tenant_name=self.email_name,
                    provider_subject=self.existing_subject,
                ),
            )
        found.extend(self.extra_email)
        return tuple(found)

    def list_bound_accounts(
        self,
        *,
        provider: str,
        issuer: str,
        subject: str,
    ) -> tuple[BoundExternalAccount, ...]:
        del provider, issuer, subject
        accounts: list[BoundExternalAccount] = []
        if self.by_subject is not None:
            accounts.append(
                BoundExternalAccount(
                    user=self.by_subject,
                    tenant_slug=self.bound_slug,
                    tenant_name=self.bound_name,
                ),
            )
        accounts.extend(self.extra_bound)
        return tuple(accounts)

    def user_provider_subject(self, *, tenant_id, user_id, provider: str) -> str | None:
        del tenant_id, user_id, provider
        return self.existing_subject

    def link(self, identity: NewExternalIdentity) -> None:
        if self.conflict:
            raise ExternalIdentityConflictError()
        self.linked.append(identity)


class FakeVerifier:
    """Returns a canned identity or a verification error."""

    def __init__(self, result: VerifiedExternalIdentity | OAuthVerificationError) -> None:
        self.result = result
        self.calls = 0

    def redeem(self, command: RedeemOAuthCodeCommand) -> VerifiedExternalIdentity:
        self.calls += 1
        if isinstance(self.result, OAuthVerificationError):
            raise self.result
        return self.result


def _handler(
    identities: FakeIdentities,
    verifier: FakeVerifier,
    *,
    providers: dict[str, OAuthClientConfig] | None = None,
) -> CompleteExternalLoginHandler:
    settings = Settings.model_validate({"jwt_secret_key": "test-jwt-secret-key-minimum-32-characters"})
    return CompleteExternalLoginHandler(
        providers=providers if providers is not None else {"google": _google_config()},
        identities=identities,
        verifier=verifier,
        selection_tokens=JwtTenantSelectionTokenService(settings),
    )


def _command(**overrides: str) -> CompleteExternalLoginCommand:
    payload = {
        "provider": "google",
        "tenant_slug": "north-barn",
        "redirect_uri": REDIRECT,
        "code": "auth-code-should-not-leak",
        "code_verifier": VERIFIER,
        "nonce": NONCE,
    }
    payload.update(overrides)
    return CompleteExternalLoginCommand(**payload)


def _identity(**overrides: str) -> VerifiedExternalIdentity:
    payload = {
        "provider": "google",
        "issuer": "https://accounts.google.com",
        "subject": "google-subject-1",
        "email": "lead@example.com",
    }
    payload.update(overrides)
    return VerifiedExternalIdentity(**payload)


def test_start_url_omits_client_secret() -> None:
    github = OAuthClientConfig(
        provider="github",
        client_id="github-client",
        client_secret=CLIENT_SECRET,
        redirect_uris=(GITHUB_REDIRECT,),
        issuer="https://github.com",
    )
    handler = StartExternalLoginHandler(
        providers={"google": _google_config(), "github": github},
        urls=ProviderAuthorizationUrlBuilder(),
    )
    google_url = handler.handle(
        StartExternalLoginCommand(
            provider="google",
            redirect_uri=REDIRECT,
            state=STATE,
            nonce=NONCE,
            code_challenge=CHALLENGE,
        ),
    )
    github_url = handler.handle(
        StartExternalLoginCommand(
            provider="github",
            redirect_uri=GITHUB_REDIRECT,
            state=STATE,
            nonce=NONCE,
            code_challenge=CHALLENGE,
        ),
    )
    assert google_url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert github_url.startswith("https://github.com/login/oauth/authorize?")
    assert CLIENT_SECRET not in google_url
    assert CLIENT_SECRET not in github_url
    assert "client_secret" not in google_url
    assert "nonce=" in google_url


def test_start_rejects_unknown_redirect_and_disabled_provider() -> None:
    handler = StartExternalLoginHandler(providers={"google": _google_config()}, urls=ProviderAuthorizationUrlBuilder())
    with pytest.raises(OAuthProviderDisabledError):
        handler.handle(
            StartExternalLoginCommand(
                provider="google",
                redirect_uri="https://evil.example/callback",
                state=STATE,
                nonce=NONCE,
                code_challenge=CHALLENGE,
            ),
        )
    with pytest.raises(OAuthProviderDisabledError):
        handler.handle(
            StartExternalLoginCommand(
                provider="github",
                redirect_uri=GITHUB_REDIRECT,
                state=STATE,
                nonce=NONCE,
                code_challenge=CHALLENGE,
            ),
        )


class _NoopUsers:
    def adopt_idp_display_name(self, **_kwargs: object) -> bool:
        return False


def _select(identities: FakeIdentities, selection: ExternalLoginSelection, slug: str):
    from decimal import Decimal

    from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettings
    from piggies_vetpharma_track.infrastructure.cache.redis_session_store import NullSessionStore

    settings = Settings.model_validate({"jwt_secret_key": "test-jwt-secret-key-minimum-32-characters"})

    class _Settings:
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

    return SelectExternalTenantHandler(
        identities=identities,
        users=_NoopUsers(),  # type: ignore[arg-type]
        tokens=JwtAccessTokenService(settings),
        selection_tokens=JwtTenantSelectionTokenService(settings),
        settings=_Settings(),  # type: ignore[arg-type]
        sessions=NullSessionStore(),
        jwt_expire_minutes=30,
        session_max_concurrent=5,
    ).handle(SelectExternalTenantCommand(selection_token=selection.selection_token, tenant_slug=slug))


def test_first_link_waits_until_the_tenant_is_chosen() -> None:
    user = _user()
    identities = FakeIdentities(by_email=user)
    selection = _handler(identities, FakeVerifier(_identity())).handle(_command())
    assert isinstance(selection, ExternalLoginSelection)
    assert identities.linked == []
    settings = Settings.model_validate({"jwt_secret_key": "test-jwt-secret-key-minimum-32-characters"})
    from piggies_vetpharma_track.application.ports.membership_status import MembershipGate
    from piggies_vetpharma_track.infrastructure.cache.redis_session_store import NullSessionStore

    class _Memberships:
        def load(self, *, tenant_id, user_id):  # noqa: ANN001
            del tenant_id, user_id
            return MembershipGate(is_active=True, session_idle_timeout_minutes=15)

    with pytest.raises(InvalidTokenError):
        ResolveAuthContextHandler(
            tokens=JwtAccessTokenService(settings),
            sessions=NullSessionStore(),
            memberships=_Memberships(),
        ).handle(selection.selection_token)
    issued = _select(identities, selection, "north-barn")
    assert issued.context.user_id == user.user_id
    assert issued.context.email == user.email
    assert identities.linked[0].subject == "google-subject-1"
    assert identities.linked[0].email_at_link == "lead@example.com"
    assert user.password_hash == "argon2-hash-unchanged"


def test_linked_account_still_chooses_and_can_join_another_tenant() -> None:
    bound = _user(email="bound@example.com")
    identities = FakeIdentities(by_subject=bound)
    issued = _handler(identities, FakeVerifier(_identity())).handle(_command(tenant_slug=""))
    assert isinstance(issued, ExternalLoginSelection)
    assert issued.tenants[0].user_id == bound.user_id
    assert identities.linked == []

    other = _user(email="lead@example.com")
    identities.by_email = other
    identities.email_slug = "other-barn"
    identities.email_name = "Other Barn"
    joined = _handler(identities, FakeVerifier(_identity())).handle(_command(tenant_slug="other-barn"))
    assert isinstance(joined, ExternalLoginSelection)
    assert {item.slug for item in joined.tenants} == {"north-barn", "other-barn"}
    assert identities.linked == []
    entered = _select(identities, joined, "other-barn")
    assert entered.context.user_id == other.user_id
    assert identities.linked[0].tenant_id == other.tenant_id

    unlinked = FakeIdentities()
    with pytest.raises(ExternalLoginRejectedError) as caught:
        _handler(unlinked, FakeVerifier(_identity())).handle(_command(tenant_slug=""))
    assert caught.value.reason == "unknown_user"
    assert unlinked.linked == []


def test_one_or_several_tenants_always_require_a_choice() -> None:
    first = _user(email="lead@example.com")
    second = _user(email="lead@example.com")
    identities = FakeIdentities(by_subject=first)
    identities.extra_bound.append(
        BoundExternalAccount(user=second, tenant_slug="south-barn", tenant_name="South Barn"),
    )
    choice = _handler(identities, FakeVerifier(_identity())).handle(_command(tenant_slug="south-barn"))
    assert isinstance(choice, ExternalLoginSelection)
    assert {item.slug for item in choice.tenants} == {"north-barn", "south-barn"}
    assert identities.linked == []
    chosen = _select(identities, choice, "south-barn")
    assert chosen.context.user_id == second.user_id


def test_existing_subject_does_not_relink_by_email() -> None:
    bound = _user(email="bound@example.com")
    identities = FakeIdentities(by_subject=bound, by_email=_user(email="other@example.com"))
    issued = _handler(identities, FakeVerifier(_identity(email="other@example.com"))).handle(_command())
    assert isinstance(issued, ExternalLoginSelection)
    assert issued.tenants[0].user_id == bound.user_id
    assert identities.linked == []


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        ({"by_email": None}, "unknown_user"),
        ({"by_email": _user(active=False)}, "inactive_tenant"),
        ({"by_email": _user(), "existing_subject": "already-bound"}, "subject_taken"),
    ],
)
def test_link_rejections(setup: dict[str, object], reason: str) -> None:
    identities = FakeIdentities(**setup)  # type: ignore[arg-type]
    with pytest.raises(ExternalLoginRejectedError) as caught:
        _handler(identities, FakeVerifier(_identity())).handle(_command())
    assert caught.value.reason == reason
    assert str(caught.value) == "Invalid credentials"
    assert identities.linked == []


def test_select_reports_a_link_conflict() -> None:
    identities = FakeIdentities(by_email=_user(), conflict=True)
    selection = _handler(identities, FakeVerifier(_identity())).handle(_command())
    assert isinstance(selection, ExternalLoginSelection)
    with pytest.raises(ExternalLoginRejectedError) as caught:
        _select(identities, selection, "north-barn")
    assert caught.value.reason == "link_conflict"


def test_private_email_and_bad_issuer_and_redirect_do_not_call_link() -> None:
    identities = FakeIdentities(by_email=_user())
    verifier = FakeVerifier(_identity(email="dev@users.noreply.github.com"))
    with pytest.raises(ExternalLoginRejectedError) as private:
        _handler(identities, verifier).handle(_command())
    assert private.value.reason == "private_email"
    assert identities.linked == []

    bad_issuer = FakeVerifier(_identity(issuer="https://evil.example"))
    with pytest.raises(ExternalLoginRejectedError) as issuer:
        _handler(identities, bad_issuer).handle(_command())
    assert issuer.value.reason == "bad_issuer"

    with pytest.raises(ExternalLoginRejectedError) as redirect:
        _handler(identities, FakeVerifier(_identity())).handle(_command(redirect_uri="https://evil.example/cb"))
    assert redirect.value.reason == "redirect_rejected"
    assert verifier.calls == 1


def test_verifier_failure_and_disabled_provider() -> None:
    identities = FakeIdentities(by_email=_user())
    verifier = FakeVerifier(OAuthVerificationError("bad_nonce"))
    with pytest.raises(ExternalLoginRejectedError) as caught:
        _handler(identities, verifier).handle(_command())
    assert caught.value.reason == "bad_nonce"
    with pytest.raises(OAuthProviderDisabledError):
        _handler(identities, verifier, providers={}).handle(_command())


def _rsa_material() -> tuple[object, dict[str, object]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "test-key"
    jwk["alg"] = "RS256"
    jwk["use"] = "sig"
    return private_key, {"keys": [jwk]}


def _google_token(private_key: object, **claims: object) -> str:
    now = int(time.time())
    payload: dict[str, object] = {
        "iss": "https://accounts.google.com",
        "aud": "google-client",
        "sub": "google-subject-1",
        "email": "Lead@Example.com",
        "email_verified": True,
        "nonce": NONCE,
        "iat": now,
        "exp": now + 300,
    }
    payload.update(claims)
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "test-key"})


def test_google_id_token_accepts_verified_email_and_normalizes_it() -> None:
    private_key, jwks = _rsa_material()
    claims = verify_google_id_token(
        _google_token(private_key),
        jwks=jwks,
        audience="google-client",
        nonce=NONCE,
    )
    assert claims["email"] == "lead@example.com"
    assert claims["iss"] == "https://accounts.google.com"


@pytest.mark.parametrize(
    ("claims", "reason"),
    [
        ({"iss": "https://evil.example"}, "bad_issuer"),
        ({"aud": "other-client"}, "bad_audience"),
        ({"nonce": "wrong-nonce-value-not-the-cookie"}, "bad_nonce"),
        ({"email_verified": False}, "unverified_email"),
        ({"exp": int(time.time()) - 120}, "expired_token"),
        ({"email": "me@users.noreply.github.com"}, "private_email"),
    ],
)
def test_google_id_token_rejections(claims: dict[str, object], reason: str) -> None:
    private_key, jwks = _rsa_material()
    with pytest.raises(OAuthVerificationError) as caught:
        verify_google_id_token(
            _google_token(private_key, **claims),
            jwks=jwks,
            audience="google-client",
            nonce=NONCE,
        )
    assert caught.value.reason == reason


def test_google_id_token_missing_nonce_claim() -> None:
    private_key, jwks = _rsa_material()
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": "google-client",
            "sub": "google-subject-1",
            "email": "lead@example.com",
            "email_verified": True,
            "iat": now,
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    with pytest.raises(OAuthVerificationError) as caught:
        verify_google_id_token(token, jwks=jwks, audience="google-client", nonce=NONCE)
    assert caught.value.reason == "bad_nonce"


def test_github_email_selection() -> None:
    assert (
        select_github_primary_email([{"email": "Lead@Example.com", "primary": True, "verified": True}])
        == "lead@example.com"
    )
    with pytest.raises(OAuthVerificationError) as unverified:
        select_github_primary_email([{"email": "lead@example.com", "primary": True, "verified": False}])
    assert unverified.value.reason == "unverified_email"
    with pytest.raises(OAuthVerificationError) as private:
        select_github_primary_email(
            [{"email": "123+dev@users.noreply.github.com", "primary": True, "verified": True}],
        )
    assert private.value.reason == "private_email"


def test_httpx_google_redeem_and_github_redeem() -> None:
    private_key, jwks = _rsa_material()
    token = _google_token(private_key)

    def google_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            assert b"client_secret" in request.content
            return httpx.Response(200, json={"id_token": token})
        if request.url.path.endswith("/certs"):
            return httpx.Response(200, json=jwks)
        return httpx.Response(404)

    google = HttpxOAuthIdentityVerifier(
        providers={"google": _google_config()},
        client=httpx.Client(transport=httpx.MockTransport(google_handler)),
    )
    identity = google.redeem(
        RedeemOAuthCodeCommand(
            provider="google",
            code="auth-code-should-not-leak",
            code_verifier=VERIFIER,
            redirect_uri=REDIRECT,
            nonce=NONCE,
        ),
    )
    assert identity.email == "lead@example.com"
    assert identity.subject == "google-subject-1"

    def github_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "github.com" and request.url.path.endswith("/access_token"):
            return httpx.Response(200, json={"access_token": "gho_test_token"})
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": 42})
        if request.url.path == "/user/emails":
            return httpx.Response(
                200,
                json=[{"email": "lead@example.com", "primary": True, "verified": True}],
            )
        return httpx.Response(404)

    github_config = OAuthClientConfig(
        provider="github",
        client_id="github-client",
        client_secret=CLIENT_SECRET,
        redirect_uris=(GITHUB_REDIRECT,),
        issuer="https://github.com",
    )
    github = HttpxOAuthIdentityVerifier(
        providers={"github": github_config},
        client=httpx.Client(transport=httpx.MockTransport(github_handler)),
    )
    github_identity = github.redeem(
        RedeemOAuthCodeCommand(
            provider="github",
            code="github-code",
            code_verifier=VERIFIER,
            redirect_uri=GITHUB_REDIRECT,
            nonce=NONCE,
        ),
    )
    assert github_identity.issuer == "https://github.com"
    assert github_identity.subject == "42"
    assert github_identity.email == "lead@example.com"


def test_settings_reject_partial_oauth_config() -> None:
    blank = {
        "google_oauth_client_id": "",
        "google_oauth_client_secret": "",
        "google_oauth_redirect_uris": "",
        "github_oauth_client_id": "",
        "github_oauth_client_secret": "",
        "github_oauth_redirect_uris": "",
    }
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {
                "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
                **blank,
                "google_oauth_client_id": "google-client",
            },
        )
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {
                "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
                **blank,
                "github_oauth_client_id": "github-client",
                "github_oauth_client_secret": CLIENT_SECRET,
                "github_oauth_redirect_uris": "http://evil.example/callback",
            },
        )


def test_blank_oauth_settings_stay_disabled() -> None:
    settings = Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "google_oauth_client_id": "",
            "google_oauth_client_secret": "",
            "google_oauth_redirect_uris": "",
            "github_oauth_client_id": "",
            "github_oauth_client_secret": "",
            "github_oauth_redirect_uris": "",
        },
    )
    assert settings.google_oauth_client_id == ""
    assert settings.github_oauth_client_secret == ""
