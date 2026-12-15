"""HTTP integration tests for owned JWT auth and FR-1.4 site authorization."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_APPROVER, ROLE_DISPATCH
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers
from support.password_session import access_token


@pytest.fixture
def auth_settings() -> Settings:
    return isolated_auth_settings()


@pytest.fixture
def auth_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed_user(
    engine: Engine,
    *,
    tenant_slug: str,
    email: str,
    password: str,
    role_code: str = ROLE_DISPATCH,
    is_active: bool = True,
    site_code: str = "SITE-A",
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO tenant (id, name, slug, is_active)
                VALUES (:id, :name, :slug, :is_active)
                """
            ),
            {
                "id": tenant_id,
                "name": tenant_slug,
                "slug": tenant_slug,
                "is_active": is_active,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, :display_name, :display_name, false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "display_name": "Manager",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO role (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": role_id,
                "code": role_code,
                "name": role_code,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": site_id,
                "code": site_code,
                "name": site_code,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                VALUES (:tenant_id, :user_id, :role_id, :site_id)
                """
            ),
            {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "role_id": role_id,
                "site_id": site_id,
            },
        )
    return tenant_id, user_id, site_id


def _login(client: TestClient, *, tenant_slug: str, email: str, password: str) -> str:
    return access_token(client, tenant_slug=tenant_slug, email=email, password=password)


def test_token_and_me_round_trip(auth_client: TestClient, db_engine: Engine) -> None:
    tenant_id, user_id, site_id = _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="lead@example.com",
        password="s3cret-password",
    )
    token = _login(
        auth_client,
        tenant_slug="north-barn",
        email="lead@example.com",
        password="s3cret-password",
    )

    me = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_body = me.json()
    assert me_body["tenant_id"] == str(tenant_id)
    assert me_body["user_id"] == str(user_id)
    assert me_body["email"] == "lead@example.com"
    assert me_body["role_codes"] == [ROLE_DISPATCH]
    assert me_body["site_role_grants"] == [
        {"role_code": ROLE_DISPATCH, "site_id": str(site_id)},
    ]


def test_token_rejects_bad_password(auth_client: TestClient, db_engine: Engine) -> None:
    _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="lead@example.com",
        password="s3cret-password",
    )
    wrong = auth_client.post(
        "/api/v1/auth/token",
        json={"email": "lead@example.com", "password": "nope"},
    )
    unknown = auth_client.post(
        "/api/v1/auth/token",
        json={"email": "missing@example.com", "password": "nope"},
    )
    assert wrong.status_code == 401
    assert unknown.status_code == 401
    # correlation_id is per request by design; every other field must match so the caller cannot
    # tell a wrong password from an unknown account.
    wrong_error = dict(wrong.json()["error"])
    unknown_error = dict(unknown.json()["error"])
    assert wrong_error.pop("correlation_id")
    assert unknown_error.pop("correlation_id")
    assert wrong_error == unknown_error
    assert wrong_error["error_code"] == "INVALID_CREDENTIALS"


@pytest.mark.parametrize(
    "headers",
    [
        None,
        {"Authorization": "Bearer not-a-jwt"},
    ],
)
def test_me_rejects_missing_or_garbage_token(
    auth_client: TestClient,
    headers: dict[str, str] | None,
) -> None:
    response = auth_client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["error_code"] == "INVALID_TOKEN"


def test_approval_allows_in_scope_and_rejects_cross_site(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_id, _, granted_site = _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="approver@example.com",
        password="s3cret-password",
        role_code=ROLE_APPROVER,
        site_code="SITE-A",
    )
    other_site = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": other_site,
                "code": "SITE-B",
                "name": "SITE-B",
            },
        )

    token = _login(
        auth_client,
        tenant_slug="north-barn",
        email="approver@example.com",
        password="s3cret-password",
    )

    denied = auth_client.post(
        "/api/v1/authorization/approval",
        headers={"Authorization": f"Bearer {token}"},
        json={"site_id": str(other_site)},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["error_code"] == "FORBIDDEN"

    allowed = auth_client.post(
        "/api/v1/authorization/approval",
        headers={"Authorization": f"Bearer {token}"},
        json={"site_id": str(granted_site)},
    )
    assert allowed.status_code == 200
    assert allowed.json()["site_id"] == str(granted_site)


def test_dispatch_rejects_cross_site_with_403(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_id, _, granted_site = _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="manager@example.com",
        password="s3cret-password",
        role_code=ROLE_DISPATCH,
    )
    other_site = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": other_site,
                "code": "SITE-B",
                "name": "SITE-B",
            },
        )

    token = _login(
        auth_client,
        tenant_slug="north-barn",
        email="manager@example.com",
        password="s3cret-password",
    )
    denied = auth_client.post(
        "/api/v1/authorization/dispatch",
        headers={"Authorization": f"Bearer {token}"},
        json={"site_id": str(other_site)},
    )
    assert denied.status_code == 403

    allowed = auth_client.post(
        "/api/v1/authorization/dispatch",
        headers={"Authorization": f"Bearer {token}"},
        json={"site_id": str(granted_site)},
    )
    assert allowed.status_code == 200


def test_authorization_uses_live_grants_not_stale_jwt_claims(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_id, user_id, site_id = _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="approver@example.com",
        password="s3cret-password",
        role_code=ROLE_APPROVER,
    )
    token = _login(
        auth_client,
        tenant_slug="north-barn",
        email="approver@example.com",
        password="s3cret-password",
    )
    assert (
        auth_client.post(
            "/api/v1/authorization/approval",
            headers={"Authorization": f"Bearer {token}"},
            json={"site_id": str(site_id)},
        ).status_code
        == 200
    )

    with db_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM user_role WHERE tenant_id = :tenant_id AND user_id = :user_id"),
            {"tenant_id": tenant_id, "user_id": user_id},
        )

    revoked = auth_client.post(
        "/api/v1/authorization/approval",
        headers={"Authorization": f"Bearer {token}"},
        json={"site_id": str(site_id)},
    )
    assert revoked.status_code == 403


def test_approval_via_barn_resolves_to_site_and_blocks_leakage(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_id, _, site_a = _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="approver@example.com",
        password="s3cret-password",
        role_code=ROLE_APPROVER,
        site_code="SITE-A",
    )
    site_b = uuid.uuid4()
    barn_b = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {"tenant_id": tenant_id, "id": site_b, "code": "SITE-B", "name": "SITE-B"},
        )
        conn.execute(
            text(
                """
                INSERT INTO barn (tenant_id, id, site_id, code, name)
                VALUES (:tenant_id, :id, :site_id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": barn_b,
                "site_id": site_b,
                "code": "BARN-B",
                "name": "BARN-B",
            },
        )

    token = _login(
        auth_client,
        tenant_slug="north-barn",
        email="approver@example.com",
        password="s3cret-password",
    )
    leak = auth_client.post(
        "/api/v1/authorization/approval",
        headers={"Authorization": f"Bearer {token}"},
        json={"barn_id": str(barn_b)},
    )
    assert leak.status_code == 403

    barn_a = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO barn (tenant_id, id, site_id, code, name)
                VALUES (:tenant_id, :id, :site_id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": barn_a,
                "site_id": site_a,
                "code": "BARN-A",
                "name": "BARN-A",
            },
        )
    ok = auth_client.post(
        "/api/v1/authorization/approval",
        headers={"Authorization": f"Bearer {token}"},
        json={"barn_id": str(barn_a)},
    )
    assert ok.status_code == 200
    assert ok.json()["site_id"] == str(site_a)


def test_assign_site_role_grant_requires_manager_at_site(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_id, manager_id, site_id = _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="manager@example.com",
        password="s3cret-password",
        role_code=ROLE_DISPATCH,
    )
    other_user = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, :display_name, :display_name, false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": other_user,
                "email": "staff@example.com",
                "display_name": "Staff",
                "password_hash": "!",
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO role (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "code": ROLE_APPROVER,
                "name": ROLE_APPROVER,
            },
        )

    token = _login(
        auth_client,
        tenant_slug="north-barn",
        email="manager@example.com",
        password="s3cret-password",
    )
    created = auth_client.post(
        "/api/v1/authorization/site-role-grants",
        headers=bearer_headers(token),
        json={
            "user_id": str(other_user),
            "role_code": ROLE_APPROVER,
            "site_id": str(site_id),
        },
    )
    assert created.status_code == 201
    assert created.json() == {"role_code": ROLE_APPROVER, "site_id": str(site_id)}
    assert manager_id  # seeded manager retained for clarity
