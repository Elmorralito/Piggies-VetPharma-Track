"""HTTP social login against Postgres: link existing users, keep password login."""

from __future__ import annotations

import logging
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.oauth_client import (
    OAuthVerificationError,
    RedeemOAuthCodeCommand,
    VerifiedExternalIdentity,
)
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings, get_oauth_identity_verifier

REDIRECT = "http://127.0.0.1:3000/api/auth/oauth/google/callback"
GITHUB_REDIRECT = "http://127.0.0.1:3000/api/auth/oauth/github/callback"
STATE = "s" * 43
NONCE = "n" * 43
VERIFIER = "v" * 43
CHALLENGE = "c" * 43
AUTH_CODE = "auth-code-should-not-appear-in-logs"


class ScriptedVerifier:
    """Test double for the OAuth code exchange."""

    def __init__(self, identity: VerifiedExternalIdentity | None = None, reason: str | None = None) -> None:
        self.identity = identity
        self.reason = reason
        self.calls = 0

    def redeem(self, command: RedeemOAuthCodeCommand) -> VerifiedExternalIdentity:
        self.calls += 1
        if self.reason is not None:
            raise OAuthVerificationError(self.reason)
        if self.identity is None:
            raise OAuthVerificationError("bad_token")
        return self.identity


@pytest.fixture
def oauth_settings() -> Settings:
    return Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "jwt_expire_minutes": 30,
            "google_oauth_client_id": "google-client",
            "google_oauth_client_secret": "google-test-client-secret",
            "google_oauth_redirect_uris": REDIRECT,
            "github_oauth_client_id": "github-client",
            "github_oauth_client_secret": "github-test-client-secret",
            "github_oauth_redirect_uris": GITHUB_REDIRECT,
        },
    )


def _seed_user(engine: Engine, *, tenant_slug: str, email: str, password: str) -> tuple[uuid.UUID, uuid.UUID, str]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    password_hash = hasher.hash(password)
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": tenant_slug, "slug": tenant_slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'User', 'User', false, :password_hash)
                """
            ),
            {"tenant_id": tenant_id, "id": user_id, "email": email, "password_hash": password_hash},
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'inventory_manager', 'IM')"),
            {"tenant_id": tenant_id, "id": role_id},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'SITE', 'Site')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                VALUES (:tenant_id, :user_id, :role_id, :site_id)
                """
            ),
            {"tenant_id": tenant_id, "user_id": user_id, "role_id": role_id, "site_id": site_id},
        )
    return tenant_id, user_id, password_hash


def _client(engine: Engine, settings: Settings, verifier: ScriptedVerifier) -> TestClient:
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=settings, engine=engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_oauth_identity_verifier] = lambda: verifier
    return TestClient(app)


def _callback(provider: str = "google", **overrides: str) -> dict[str, str]:
    body = {
        "provider": provider,
        "tenant_slug": "north-barn",
        "redirect_uri": REDIRECT if provider == "google" else GITHUB_REDIRECT,
        "code": AUTH_CODE,
        "code_verifier": VERIFIER,
        "nonce": NONCE,
        "state": STATE,
    }
    body.update(overrides)
    return body


def _identity(provider: str, *, email: str, subject: str) -> VerifiedExternalIdentity:
    issuer = "https://accounts.google.com" if provider == "google" else "https://github.com"
    return VerifiedExternalIdentity(provider=provider, issuer=issuer, subject=subject, email=email)


def test_password_login_chooses_a_tenant_before_the_session(db_engine: Engine, oauth_settings: Settings) -> None:
    _seed_user(db_engine, tenant_slug="north-barn", email="lead@example.com", password="s3cret-password")
    verifier = ScriptedVerifier()
    with _client(db_engine, oauth_settings, verifier) as client:
        response = client.post(
            "/api/v1/auth/token",
            json={"email": "lead@example.com", "password": "s3cret-password"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["selection_required"] is True
        assert "access_token" not in body
        early = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['selection_token']}"})
        assert early.status_code == 401
        picked = client.post(
            "/api/v1/auth/oauth/select-tenant",
            json={"selection_token": body["selection_token"], "tenant_slug": "north-barn"},
        )
        assert picked.status_code == 200, picked.text
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {picked.json()['access_token']}"})
    assert me.status_code == 200
    assert verifier.calls == 0


@pytest.mark.parametrize("provider", ["google", "github"])
def test_social_login_links_existing_user_and_does_not_grant_roles(
    db_engine: Engine,
    oauth_settings: Settings,
    provider: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    tenant_id, user_id, password_hash = _seed_user(
        db_engine,
        tenant_slug=f"barn-{provider}",
        email="lead@example.com",
        password="s3cret-password",
    )
    verifier = ScriptedVerifier(_identity(provider, email="Lead@Example.com", subject=f"sub-{provider}"))
    caplog.set_level(logging.DEBUG)
    with _client(db_engine, oauth_settings, verifier) as client:
        response = client.post(
            "/api/v1/auth/oauth/callback",
            json=_callback(provider, tenant_slug=f"barn-{provider}"),
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["selection_required"] is True
        assert "access_token" not in body
        picked = client.post(
            "/api/v1/auth/oauth/select-tenant",
            json={"selection_token": body["selection_token"], "tenant_slug": f"barn-{provider}"},
        )
        assert picked.status_code == 200, picked.text
        token = picked.json()["access_token"]
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user_id"] == str(user_id)
    assert me.json()["tenant_id"] == str(tenant_id)
    assert me.json()["role_codes"] == ["inventory_manager"]
    assert AUTH_CODE not in caplog.text
    assert "google-test-client-secret" not in caplog.text
    with db_engine.connect() as conn:
        stored_hash = conn.execute(
            text("SELECT password_hash FROM app_user WHERE id = :id"),
            {"id": user_id},
        ).scalar_one()
        role_count = conn.execute(
            text("SELECT count(*) FROM user_role WHERE user_id = :id"),
            {"id": user_id},
        ).scalar_one()
        user_count = conn.execute(
            text("SELECT count(*) FROM app_user WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()
        link_count = conn.execute(
            text("SELECT count(*) FROM external_identity WHERE user_id = :id AND provider = :provider"),
            {"id": user_id, "provider": provider},
        ).scalar_one()
    assert stored_hash == password_hash
    assert role_count == 1
    assert user_count == 1
    assert link_count == 1


def test_callback_rejects_unknown_user_other_tenant_and_taken_subject(
    db_engine: Engine,
    oauth_settings: Settings,
) -> None:
    _seed_user(db_engine, tenant_slug="tenant-b", email="lead@example.com", password="s3cret-password")
    tenant_a, user_id, _hash = _seed_user(
        db_engine,
        tenant_slug="tenant-a",
        email="other@example.com",
        password="s3cret-password",
    )
    unknown = ScriptedVerifier(_identity("google", email="missing@example.com", subject="sub-missing"))
    with _client(db_engine, oauth_settings, unknown) as client:
        missing = client.post(
            "/api/v1/auth/oauth/callback",
            json=_callback(tenant_slug="tenant-a", code="missing-code"),
        )
    assert missing.status_code == 401
    assert missing.json()["error"]["message"] == "Invalid credentials"

    other_tenant = ScriptedVerifier(_identity("google", email="lead@example.com", subject="sub-cross"))
    with _client(db_engine, oauth_settings, other_tenant) as client:
        cross = client.post(
            "/api/v1/auth/oauth/callback",
            json=_callback(tenant_slug="tenant-a"),
        )
        assert cross.status_code == 200, cross.text
        cross_body = cross.json()
        assert {item["slug"] for item in cross_body["tenants"]} == {"tenant-b"}
        refused = client.post(
            "/api/v1/auth/oauth/select-tenant",
            json={"selection_token": cross_body["selection_token"], "tenant_slug": "tenant-a"},
        )
    assert refused.status_code == 401

    first = ScriptedVerifier(_identity("google", email="other@example.com", subject="sub-one"))
    with _client(db_engine, oauth_settings, first) as client:
        linked = client.post("/api/v1/auth/oauth/callback", json=_callback(tenant_slug="tenant-a"))
        assert linked.status_code == 200, linked.text
        chosen = client.post(
            "/api/v1/auth/oauth/select-tenant",
            json={"selection_token": linked.json()["selection_token"], "tenant_slug": "tenant-a"},
        )
    assert chosen.status_code == 200, chosen.text
    taken = ScriptedVerifier(_identity("google", email="other@example.com", subject="sub-two"))
    with _client(db_engine, oauth_settings, taken) as client:
        rejected = client.post("/api/v1/auth/oauth/callback", json=_callback(tenant_slug="tenant-a"))
    assert rejected.status_code == 401
    assert rejected.json()["error"]["error_code"] == "INVALID_CREDENTIALS"
    with db_engine.connect() as conn:
        subjects = (
            conn.execute(
                text("SELECT subject FROM external_identity WHERE tenant_id = :tenant_id"),
                {"tenant_id": tenant_a},
            )
            .scalars()
            .all()
        )
        cross_links = conn.execute(
            text(
                """
                SELECT count(*) FROM external_identity
                WHERE user_id = :user_id AND subject = 'sub-cross'
                """
            ),
            {"user_id": user_id},
        ).scalar_one()
    assert subjects == ["sub-one"]
    assert cross_links == 0

    again = ScriptedVerifier(_identity("google", email="other@example.com", subject="sub-one"))
    with _client(db_engine, oauth_settings, again) as client:
        remembered = client.post("/api/v1/auth/oauth/callback", json=_callback(tenant_slug=""))
        assert remembered.status_code == 200, remembered.text
        remembered_body = remembered.json()
        assert remembered_body["selection_required"] is True
        assert {item["slug"] for item in remembered_body["tenants"]} == {"tenant-a"}
        early = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {remembered_body['selection_token']}"},
        )
    assert early.status_code == 401

    wrong_tenant = ScriptedVerifier(_identity("google", email="other@example.com", subject="sub-one"))
    with _client(db_engine, oauth_settings, wrong_tenant) as client:
        mismatched = client.post("/api/v1/auth/oauth/callback", json=_callback(tenant_slug="tenant-b"))
        assert mismatched.status_code == 200, mismatched.text
        refused_b = client.post(
            "/api/v1/auth/oauth/select-tenant",
            json={"selection_token": mismatched.json()["selection_token"], "tenant_slug": "tenant-b"},
        )
    assert refused_b.status_code == 401
    assert refused_b.json()["error"]["message"] == "Invalid credentials"

    needs_slug = ScriptedVerifier(_identity("google", email="lead@example.com", subject="sub-new"))
    with _client(db_engine, oauth_settings, needs_slug) as client:
        discovered = client.post("/api/v1/auth/oauth/callback", json=_callback(tenant_slug=""))
    assert discovered.status_code == 200, discovered.text
    assert {item["slug"] for item in discovered.json()["tenants"]} == {"tenant-b"}


def test_one_account_enters_two_tenants_and_must_choose(
    db_engine: Engine,
    oauth_settings: Settings,
) -> None:
    tenant_a, _, _hash_a = _seed_user(
        db_engine,
        tenant_slug="barn-a",
        email="lead@example.com",
        password="s3cret-password",
    )
    tenant_b, _, _hash_b = _seed_user(
        db_engine,
        tenant_slug="barn-b",
        email="lead@example.com",
        password="s3cret-password",
    )
    verifier = ScriptedVerifier(_identity("google", email="lead@example.com", subject="sub-shared"))
    with _client(db_engine, oauth_settings, verifier) as client:
        first = client.post("/api/v1/auth/oauth/callback", json=_callback(tenant_slug="barn-a"))
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["selection_required"] is True
        assert "access_token" not in body
        assert {item["slug"] for item in body["tenants"]} == {"barn-a", "barn-b"}
        picked = client.post(
            "/api/v1/auth/oauth/select-tenant",
            json={"selection_token": body["selection_token"], "tenant_slug": "barn-b"},
        )
        assert picked.status_code == 200, picked.text
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {picked.json()['access_token']}"},
        )
        assert me.json()["tenant_id"] == str(tenant_b)
        assert me.json()["tenant_id"] != str(tenant_a)
        rejected = client.post(
            "/api/v1/auth/oauth/select-tenant",
            json={"selection_token": body["selection_token"], "tenant_slug": "somewhere-else"},
        )
    assert rejected.status_code == 401


def test_disabled_provider_and_redirect_mismatch(db_engine: Engine) -> None:
    disabled = Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "google_oauth_client_id": "",
            "google_oauth_client_secret": "",
            "google_oauth_redirect_uris": "",
            "github_oauth_client_id": "",
            "github_oauth_client_secret": "",
            "github_oauth_redirect_uris": "",
        },
    )
    verifier = ScriptedVerifier(_identity("google", email="lead@example.com", subject="sub"))
    with _client(db_engine, disabled, verifier) as client:
        providers = client.get("/api/v1/auth/oauth/providers")
        start = client.post(
            "/api/v1/auth/oauth/authorize",
            json={
                "provider": "google",
                "tenant_slug": "north-barn",
                "redirect_uri": REDIRECT,
                "state": STATE,
                "nonce": NONCE,
                "code_challenge": CHALLENGE,
            },
        )
    assert providers.json() == {
        "google": False,
        "github": False,
        "cognito": False,
        "direct_portal": True,
    }
    assert start.status_code == 404
    assert verifier.calls == 0


def test_public_direct_auth_cutover_portal_via_cognito(
    db_engine: Engine,
    oauth_settings: Settings,
) -> None:
    """PUBLIC_DIRECT_AUTH=false: portal UI flags on; LAN password + direct OAuth stay off."""
    cutover = oauth_settings.model_copy(
        update={
            "public_direct_auth": False,
            "cognito_issuer_url": "https://cognito-idp.us-east-2.amazonaws.com/us-east-2_test",
            "cognito_app_client_id": "test-client",
        },
    )
    verifier = ScriptedVerifier(_identity("google", email="lead@example.com", subject="sub"))
    with _client(db_engine, cutover, verifier) as client:
        providers = client.get("/api/v1/auth/oauth/providers")
        start = client.post(
            "/api/v1/auth/oauth/authorize",
            json={
                "provider": "google",
                "tenant_slug": "north-barn",
                "redirect_uri": REDIRECT,
                "state": STATE,
                "nonce": NONCE,
                "code_challenge": CHALLENGE,
            },
        )
        password = client.post(
            "/api/v1/auth/token",
            json={"email": "lead@example.com", "password": "s3cret-password"},
        )
    assert providers.json() == {
        "google": True,
        "github": True,
        "cognito": True,
        "direct_portal": True,
    }
    assert start.status_code == 404
    assert password.status_code == 404
    assert verifier.calls == 0


def test_redirect_mismatch_does_not_redeem(db_engine: Engine, oauth_settings: Settings) -> None:
    verifier = ScriptedVerifier(_identity("google", email="lead@example.com", subject="sub"))
    with _client(db_engine, oauth_settings, verifier) as client:
        response = client.post(
            "/api/v1/auth/oauth/callback",
            json=_callback(redirect_uri="https://evil.example/callback"),
        )
    assert response.status_code == 401
    assert verifier.calls == 0
