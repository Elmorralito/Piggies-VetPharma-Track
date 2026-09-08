"""HTTP integration tests for owned JWT authentication (FR-1.2)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings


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


def _seed_user(
    engine: Engine,
    *,
    tenant_slug: str,
    email: str,
    password: str,
    role_code: str = "inventory_manager",
    is_active: bool = True,
) -> tuple[uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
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
                INSERT INTO app_user (tenant_id, id, email, display_name, password_hash)
                VALUES (:tenant_id, :id, :email, :display_name, :password_hash)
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
                INSERT INTO user_role (tenant_id, user_id, role_id)
                VALUES (:tenant_id, :user_id, :role_id)
                """
            ),
            {"tenant_id": tenant_id, "user_id": user_id, "role_id": role_id},
        )
    return tenant_id, user_id


def test_token_and_me_round_trip(auth_client: TestClient, db_engine: Engine) -> None:
    tenant_id, user_id = _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="lead@example.com",
        password="s3cret-password",
    )

    token_response = auth_client.post(
        "/v1/auth/token",
        json={
            "tenant_slug": "north-barn",
            "email": "lead@example.com",
            "password": "s3cret-password",
        },
    )
    assert token_response.status_code == 200
    body = token_response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["access_token"]

    me = auth_client.get(
        "/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    me_body = me.json()
    assert me_body["tenant_id"] == str(tenant_id)
    assert me_body["user_id"] == str(user_id)
    assert me_body["email"] == "lead@example.com"
    assert me_body["role_codes"] == ["inventory_manager"]


def test_token_rejects_bad_password(auth_client: TestClient, db_engine: Engine) -> None:
    _seed_user(
        db_engine,
        tenant_slug="north-barn",
        email="lead@example.com",
        password="s3cret-password",
    )
    response = auth_client.post(
        "/v1/auth/token",
        json={
            "tenant_slug": "north-barn",
            "email": "lead@example.com",
            "password": "nope",
        },
    )
    assert response.status_code == 401
    assert response.json()["error"]["error_code"] == "INVALID_CREDENTIALS"


def test_me_rejects_missing_bearer(auth_client: TestClient) -> None:
    response = auth_client.get("/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["error_code"] == "INVALID_TOKEN"


def test_me_rejects_garbage_token(auth_client: TestClient) -> None:
    response = auth_client.get(
        "/v1/auth/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["error_code"] == "INVALID_TOKEN"
