"""Smoke tests for frontend-support catalog/procurement/compliance/feed-mill APIs."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH, ROLE_VETERINARIAN
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import bearer_headers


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
def api_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed_user(engine: Engine) -> dict[str, object]:
    hasher = Argon2PasswordHasher()
    password = "correct-horse-battery"
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    manager_role_id = uuid.uuid4()
    vet_role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    slug = f"t-{tenant_id.hex[:8]}"
    email = f"u-{user_id.hex[:8]}@example.com"

    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tenant (id, name, slug, is_active, pen_bin_hierarchy_enabled) "
                "VALUES (:id, :name, :slug, true, true)"
            ),
            {"id": tenant_id, "name": slug, "slug": slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (tenant_id, id, email, display_name, password_hash)
                VALUES (:tenant_id, :id, :email, 'User', :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "password_hash": hasher.hash(password),
            },
        )
        for role_id, code in (
            (manager_role_id, ROLE_DISPATCH),
            (vet_role_id, ROLE_VETERINARIAN),
        ):
            conn.execute(
                text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
                {"tenant_id": tenant_id, "id": role_id, "code": code, "name": code},
            )
        conn.execute(
            text(
                "INSERT INTO site (tenant_id, id, code, name, timezone)"
                " VALUES (:tenant_id, :id, 'S1', 'Site One', 'UTC')"
            ),
            {"tenant_id": tenant_id, "id": site_id},
        )
        for role_id in (manager_role_id, vet_role_id):
            conn.execute(
                text(
                    "INSERT INTO user_role (tenant_id, user_id, role_id, site_id)"
                    " VALUES (:tenant_id, :user_id, :role_id, :site_id)"
                ),
                {
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "role_id": role_id,
                    "site_id": site_id,
                },
            )

    return {
        "tenant_slug": slug,
        "email": email,
        "password": password,
        "site_id": site_id,
    }


def _login(client: TestClient, world: dict[str, object]) -> str:
    response = client.post(
        "/api/v1/auth/token",
        json={
            "tenant_slug": world["tenant_slug"],
            "email": world["email"],
            "password": world["password"],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_frontend_support_apis_smoke(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_user(db_engine)
    token = _login(api_client, world)
    site_id = str(world["site_id"])

    tree = api_client.get("/api/v1/locations/tree", headers=bearer_headers(token))
    assert tree.status_code == 200, tree.text
    assert len(tree.json()["sites"]) == 1

    barn = api_client.post(
        "/api/v1/locations/barns",
        headers=bearer_headers(token, idempotency_key="barn-1"),
        json={"site_id": site_id, "code": "B1", "name": "Barn 1"},
    )
    assert barn.status_code == 201, barn.text
    barn_id = barn.json()["id"]

    pen = api_client.post(
        "/api/v1/locations/pens",
        headers=bearer_headers(token, idempotency_key="pen-1"),
        json={"barn_id": barn_id, "code": "P1", "name": "Pen 1"},
    )
    assert pen.status_code == 201, pen.text
    pen_id = pen.json()["id"]

    bin_resp = api_client.post(
        "/api/v1/locations/bins",
        headers=bearer_headers(token, idempotency_key="bin-1"),
        json={"pen_id": pen_id, "code": "BIN1", "name": "Bin 1"},
    )
    assert bin_resp.status_code == 201, bin_resp.text

    medical_product = api_client.post(
        "/api/v1/products",
        headers=bearer_headers(token, idempotency_key="product-med"),
        json={
            "code": "MED-1",
            "name": "Antibiotic",
            "item_class": "medical_product",
            "base_uom": "ml",
            "medical": {
                "requires_vfd": True,
                "withdrawal_days": 7,
                "storage_condition": "refrigerated",
            },
        },
    )
    assert medical_product.status_code == 201, medical_product.text

    medical = api_client.post(
        "/api/v1/items",
        headers=bearer_headers(token, idempotency_key="item-med"),
        json={"reference_product_id": medical_product.json()["id"]},
    )
    assert medical.status_code == 201, medical.text
    medical_id = medical.json()["id"]

    got = api_client.get(f"/api/v1/items/{medical_id}", headers=bearer_headers(token))
    assert got.status_code == 200, got.text
    assert got.json()["medical"]["requires_vfd"] is True

    feed_product = api_client.post(
        "/api/v1/products",
        headers=bearer_headers(token, idempotency_key="product-feed"),
        json={
            "code": "FEED-1",
            "name": "Corn",
            "item_class": "feed_ingredient",
            "base_uom": "kg",
        },
    )
    assert feed_product.status_code == 201, feed_product.text

    feed = api_client.post(
        "/api/v1/items",
        headers=bearer_headers(token, idempotency_key="item-feed"),
        json={"reference_product_id": feed_product.json()["id"]},
    )
    assert feed.status_code == 201, feed.text
    feed_id = feed.json()["id"]
    assert feed.json()["is_feed_ingredient"] is True

    supplier = api_client.post(
        "/api/v1/procurement/suppliers",
        headers=bearer_headers(token, idempotency_key="sup-1"),
        json={"code": "SUP1", "name": "Supplier One"},
    )
    assert supplier.status_code == 201, supplier.text
    supplier_id = supplier.json()["id"]

    po = api_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=bearer_headers(token, idempotency_key="po-1"),
        json={
            "supplier_id": supplier_id,
            "destination_site_id": site_id,
            "po_number": "PO-100",
            "lines": [
                {
                    "item_id": medical_id,
                    "line_number": 1,
                    "qty_ordered": "10",
                    "qty_uom": "ml",
                    "unit_cost": "1.50",
                    "currency": "USD",
                }
            ],
        },
    )
    assert po.status_code == 201, po.text
    po_id = po.json()["id"]
    assert po.json()["status"] == "DRAFT"

    confirmed = api_client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/confirm",
        headers=bearer_headers(token, idempotency_key="po-confirm"),
        json={"confirmed_at": datetime.now(tz=UTC).isoformat()},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "CONFIRMED"

    group = api_client.post(
        "/api/v1/compliance/animal-groups",
        headers=bearer_headers(token, idempotency_key="ag-1"),
        json={"site_id": site_id, "code": "G1", "name": "Group 1"},
    )
    assert group.status_code == 201, group.text
    group_id = group.json()["id"]

    now = datetime.now(tz=UTC)
    vfd = api_client.post(
        "/api/v1/compliance/vfds",
        headers=bearer_headers(token, idempotency_key="vfd-1"),
        json={
            "authorization_code": "VFD-001",
            "item_id": medical_id,
            "animal_group_id": group_id,
            "dose_limit": "100",
            "dose_uom": "ml",
            "valid_from": now.isoformat(),
            "valid_to": (now + timedelta(days=30)).isoformat(),
        },
    )
    assert vfd.status_code == 201, vfd.text
    assert vfd.json()["version"] == 1

    ration = api_client.post(
        "/api/v1/feed-mill/rations",
        headers=bearer_headers(token, idempotency_key="ration-1"),
        json={
            "name": "Grower",
            "version": 1,
            "target_stage": "grow",
            "lines": [{"item_id": feed_id, "pct_inclusion": "100"}],
        },
    )
    assert ration.status_code == 201, ration.text
    ration_id = ration.json()["id"]

    batch = api_client.post(
        "/api/v1/feed-mill/batches",
        headers=bearer_headers(token, idempotency_key="batch-1"),
        json={
            "ration_id": ration_id,
            "lot_code": "FB-001",
            "quantity": "500",
            "quantity_uom": "kg",
            "produced_at": now.isoformat(),
        },
    )
    assert batch.status_code == 201, batch.text

    auth = bearer_headers(token)
    assert api_client.get("/api/v1/transfers", headers=auth).status_code == 200
    assert api_client.get("/api/v1/counts", headers=auth).status_code == 200
    assert api_client.get("/api/v1/replenishment/requests", headers=auth).status_code == 200
    assert api_client.get("/api/v1/replenishment/policies", headers=auth).status_code == 200
    assert api_client.get("/api/v1/procurement/suppliers", headers=auth).status_code == 200
    assert (
        api_client.get(
            "/api/v1/compliance/vfds",
            headers=auth,
            params={"site_id": str(site_id)},
        ).status_code
        == 200
    )
    assert (
        api_client.get(
            f"/api/v1/compliance/animal-groups?site_id={site_id}",
            headers=auth,
        ).status_code
        == 200
    )
