"""API tests for tenant settings module flags."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN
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
) -> uuid.UUID:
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
                VALUES (:tenant_id, :id, :email, :display_name, :display_name, false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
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
    return site_id


def _login(client: TestClient, *, tenant_slug: str, email: str, password: str) -> str:
    return access_token(client, tenant_slug=tenant_slug, email=email, password=password)


def test_module_flags_gate_compliance_and_replenishment(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    site_id = _seed_admin(
        db_engine,
        tenant_slug="mods",
        email="admin@mods.test",
        password="s3cret-password",
    )
    token = _login(
        auth_client,
        tenant_slug="mods",
        email="admin@mods.test",
        password="s3cret-password",
    )
    headers = bearer_headers(token)

    got = auth_client.get("/api/v1/tenant/settings", headers=headers)
    assert got.status_code == 200
    body = got.json()
    assert body["compliance_module_enabled"] is True
    assert body["replenishment_module_enabled"] is True
    assert body["transfers_module_enabled"] is True
    assert body["ledger_module_enabled"] is True
    assert body["feed_mill_module_enabled"] is True
    assert body["consume_module_enabled"] is True
    assert body["procurement_requests_enabled"] is True
    assert body["procurement_orders_enabled"] is True
    assert body["procurement_receive_enabled"] is True
    assert body["fefo_consume_enabled"] is True
    assert body["pen_bin_hierarchy_enabled"] is False
    assert body["count_variance_tolerance"] == "0.000000"
    assert body["count_approver_threshold"] is None
    assert body["count_stale_days"] == 7
    assert body["default_locale"] == "en_US"

    locale = auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="set-locale-es"),
        json={"default_locale": "es_LATAM"},
    )
    assert locale.status_code == 200
    assert locale.json()["default_locale"] == "es_LATAM"

    disabled = auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-compliance"),
        json={"compliance_module_enabled": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["compliance_module_enabled"] is False
    assert disabled.json()["replenishment_module_enabled"] is True

    blocked = auth_client.get(
        f"/api/v1/compliance/animal-groups?site_id={site_id}",
        headers=headers,
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["error_code"] == "MODULE_DISABLED"
    assert blocked.json()["error"]["details"]["module"] == "compliance"

    still_ok = auth_client.get("/api/v1/replenishment/policies", headers=headers)
    assert still_ok.status_code == 200

    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-replenishment"),
        json={"replenishment_module_enabled": False},
    )
    blocked_repl = auth_client.get("/api/v1/replenishment/policies", headers=headers)
    assert blocked_repl.status_code == 403
    assert blocked_repl.json()["error"]["error_code"] == "MODULE_DISABLED"
    assert blocked_repl.json()["error"]["details"]["module"] == "replenishment"

    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-transfers"),
        json={"transfers_module_enabled": False},
    )
    blocked_xfer = auth_client.get("/api/v1/transfers", headers=headers)
    assert blocked_xfer.status_code == 403
    assert blocked_xfer.json()["error"]["details"]["module"] == "transfers"

    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-ledger"),
        json={"ledger_module_enabled": False},
    )
    blocked_ledger = auth_client.post(
        "/api/v1/ledger/corrections",
        headers=bearer_headers(token, idempotency_key="ledger-blocked"),
        json={
            "original_transaction_id": str(uuid.uuid4()),
            "quantity": "-1",
            "reason": "test",
        },
    )
    assert blocked_ledger.status_code == 403
    assert blocked_ledger.json()["error"]["details"]["module"] == "ledger"

    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-feed-mill"),
        json={"feed_mill_module_enabled": False},
    )
    blocked_fm = auth_client.get("/api/v1/feed-mill/rations", headers=headers)
    assert blocked_fm.status_code == 403
    assert blocked_fm.json()["error"]["details"]["module"] == "feed_mill"

    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-consume"),
        json={"consume_module_enabled": False},
    )
    blocked_consume = auth_client.post("/api/v1/stock/consume", headers=headers, json={})
    assert blocked_consume.status_code == 403
    assert blocked_consume.json()["error"]["details"]["module"] == "consume"

    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-procurement-requests"),
        json={"procurement_requests_enabled": False},
    )
    blocked_requests = auth_client.get("/api/v1/purchase-requests", headers=headers)
    assert blocked_requests.status_code == 403
    assert blocked_requests.json()["error"]["details"]["module"] == "procurement_requests"

    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token, idempotency_key="disable-procurement-receive"),
        json={"procurement_receive_enabled": False},
    )
    blocked_receive = auth_client.post("/api/v1/procurement/receive-line", headers=headers, json={})
    assert blocked_receive.status_code == 403
    assert blocked_receive.json()["error"]["details"]["module"] == "procurement_receive"
