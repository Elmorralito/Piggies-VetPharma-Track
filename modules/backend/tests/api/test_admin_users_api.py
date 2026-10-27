"""API tests for tenant-admin user directory."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH, ROLE_TENANT_ADMIN
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import bearer_headers
from support.password_session import access_token


@pytest.fixture
def auth_settings() -> Settings:
    return Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "jwt_expire_minutes": 30,
        },
    )


@pytest.fixture
def auth_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed_admin(
    engine: Engine,
    *,
    tenant_slug: str,
    email: str,
    password: str,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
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
                VALUES (
                    :tenant_id, :id, :email, :admin_label, :display_name,
                    false, :password_hash
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "admin_label": "Admin",
                "display_name": "Admin",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {
                "tenant_id": tenant_id,
                "id": role_id,
                "code": ROLE_TENANT_ADMIN,
                "name": ROLE_TENANT_ADMIN,
            },
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {"tenant_id": tenant_id, "id": site_id, "code": "HQ", "name": "HQ"},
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


def test_tenant_admin_can_list_create_and_update_users(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    _seed_admin(
        db_engine,
        tenant_slug="agrorb",
        email="admin@agrorb.com",
        password="s3cret-password",
    )
    token = _login(
        auth_client,
        tenant_slug="agrorb",
        email="admin@agrorb.com",
        password="s3cret-password",
    )

    listed = auth_client.get("/api/v1/admin/users", headers=bearer_headers(token))
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1

    created = auth_client.post(
        "/api/v1/admin/users",
        headers=bearer_headers(token, idempotency_key="create-user-1"),
        json={
            "email": "ops@agrorb.com",
            "admin_label": "Ops Lead",
            "password": "ops-password-1",
            "send_platform_invite": True,
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["email"] == "ops@agrorb.com"
    assert body["admin_label"] == "Ops Lead"
    assert body["display_name_provisional"] is True
    assert body["display_name"] == "ops"
    assert body["is_active"] is True
    user_id = body["id"]

    updated = auth_client.patch(
        f"/api/v1/admin/users/{user_id}",
        headers=bearer_headers(token, idempotency_key="update-user-1"),
        json={"admin_label": "Ops Lead II", "password": "ops-password-2"},
    )
    assert updated.status_code == 200
    assert updated.json()["admin_label"] == "Ops Lead II"
    assert updated.json()["display_name"] == "ops"
    assert updated.json()["is_active"] is True

    login_new = auth_client.post(
        "/api/v1/auth/token",
        json={
            "tenant_slug": "agrorb",
            "email": "ops@agrorb.com",
            "password": "ops-password-2",
        },
    )
    assert login_new.status_code == 200

    deactivated = auth_client.post(
        f"/api/v1/admin/users/{user_id}/deactivate",
        headers=bearer_headers(token, idempotency_key="deactivate-user-1"),
        json={},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    login_blocked = auth_client.post(
        "/api/v1/auth/token",
        json={
            "tenant_slug": "agrorb",
            "email": "ops@agrorb.com",
            "password": "ops-password-2",
        },
    )
    assert login_blocked.status_code == 401


def test_cannot_deactivate_self_or_last_admin(auth_client: TestClient, db_engine: Engine) -> None:
    _tenant_id, admin_id, _site_id = _seed_admin(
        db_engine,
        tenant_slug="solo-admin",
        email="solo@agrorb.com",
        password="s3cret-password",
    )
    token = _login(
        auth_client,
        tenant_slug="solo-admin",
        email="solo@agrorb.com",
        password="s3cret-password",
    )

    self_denied = auth_client.post(
        f"/api/v1/admin/users/{admin_id}/deactivate",
        headers=bearer_headers(token, idempotency_key="deactivate-self"),
        json={},
    )
    assert self_denied.status_code == 409
    assert self_denied.json()["error"]["error_code"] == "CANNOT_DEACTIVATE_SELF"


def test_non_admin_cannot_list_users(auth_client: TestClient, db_engine: Engine) -> None:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": "x", "slug": "north"},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (
                    :tenant_id, :id, :email, :admin_label, :display_name,
                    false, :password_hash
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": "mgr@example.com",
                "admin_label": "Mgr",
                "display_name": "Mgr",
                "password_hash": hasher.hash("s3cret-password"),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {
                "tenant_id": tenant_id,
                "id": role_id,
                "code": ROLE_DISPATCH,
                "name": ROLE_DISPATCH,
            },
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {"tenant_id": tenant_id, "id": site_id, "code": "A", "name": "A"},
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

    token = _login(
        auth_client,
        tenant_slug="north",
        email="mgr@example.com",
        password="s3cret-password",
    )
    denied = auth_client.get("/api/v1/admin/users", headers=bearer_headers(token))
    assert denied.status_code == 403
