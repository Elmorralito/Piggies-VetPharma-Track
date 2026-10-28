"""API tests for purchase-request approve → convert → cancel rules."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_APPROVER, ROLE_LEDGER_WRITER
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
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
def api_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed(engine: Engine) -> tuple[str, str, str, uuid.UUID, uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    worker_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    manager_id = uuid.uuid4()
    site_id = uuid.uuid4()
    item_id = uuid.uuid4()
    supplier_id = uuid.uuid4()
    product_id = uuid.uuid4()
    password = "CorrectHorseBatteryStaple1!"
    slug = f"pr-{tenant_id.hex[:8]}"
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )
        for user_id, email in (
            (worker_id, "worker@ex.test"),
            (approver_id, "approver@ex.test"),
            (manager_id, "manager@ex.test"),
        ):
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
                    "display_name": email,
                    "password_hash": hasher.hash(password),
                },
            )
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name, timezone, is_active)
                VALUES (:tenant_id, :id, 'SITE1', 'Site One', 'UTC', true)
                """
            ),
            {"tenant_id": tenant_id, "id": site_id},
        )
        for role_id, code in (
            (uuid.uuid4(), ROLE_APPROVER),
            (uuid.uuid4(), ROLE_LEDGER_WRITER),
        ):
            conn.execute(
                text(
                    """
                    INSERT INTO role (tenant_id, id, code, name)
                    VALUES (:tenant_id, :id, :code, :name)
                    """
                ),
                {"tenant_id": tenant_id, "id": role_id, "code": code, "name": code},
            )
            user_for_role = approver_id if code == ROLE_APPROVER else manager_id
            if code == ROLE_LEDGER_WRITER:
                # worker also gets inventory_manager so they can create requests via site grant
                for uid in (manager_id, worker_id):
                    conn.execute(
                        text(
                            """
                            INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                            VALUES (:tenant_id, :user_id, :role_id, :site_id)
                            """
                        ),
                        {
                            "tenant_id": tenant_id,
                            "user_id": uid,
                            "role_id": role_id,
                            "site_id": site_id,
                        },
                    )
            else:
                conn.execute(
                    text(
                        """
                        INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                        VALUES (:tenant_id, :user_id, :role_id, :site_id)
                        """
                    ),
                    {
                        "tenant_id": tenant_id,
                        "user_id": user_for_role,
                        "role_id": role_id,
                        "site_id": site_id,
                    },
                )
        conn.execute(
            text(
                """
                INSERT INTO supplier (tenant_id, id, code, name, is_active)
                VALUES (:tenant_id, :id, 'SUP1', 'Supplier One', true)
                """
            ),
            {"tenant_id": tenant_id, "id": supplier_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO reference_product
                  (tenant_id, id, code, name, item_class, base_uom, is_active)
                VALUES
                  (:tenant_id, :id, 'PROD1', 'Product One', 'supply', 'kg', true)
                """
            ),
            {"tenant_id": tenant_id, "id": product_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item
                  (tenant_id, id, code, name, item_class, base_uom, is_active,
                   reference_product_id, supplier_id)
                VALUES
                  (:tenant_id, :id, 'ITEM1', 'Item One', 'supply', 'kg', true,
                   :product_id, :supplier_id)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "product_id": product_id,
                "supplier_id": supplier_id,
            },
        )
    return slug, password, str(site_id), product_id, item_id, supplier_id


def _login(client: TestClient, slug: str, email: str, password: str) -> dict[str, str]:
    return bearer_headers(access_token(client, tenant_slug=slug, email=email, password=password))


def test_purchase_request_approve_convert_and_stale_version(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    slug, password, site_id_str, product_id, item_id, supplier_id = _seed(db_engine)
    worker = _login(api_client, slug, "worker@ex.test", password)
    approver = _login(api_client, slug, "approver@ex.test", password)
    manager = _login(api_client, slug, "manager@ex.test", password)

    created = api_client.post(
        "/api/v1/purchase-requests",
        headers=with_fresh_idempotency(worker),
        json={
            "destination_site_id": site_id_str,
            "note": "Need feed",
            "lines": [
                {
                    "reference_product_id": str(product_id),
                    "qty_requested": "25",
                    "qty_uom": "kg",
                    "line_number": 1,
                }
            ],
        },
    )
    assert created.status_code == 201, created.text
    request = created.json()
    assert request["status"] == "draft"
    assert request["lines"][0]["reference_product_id"] == str(product_id)
    assert request["lines"][0]["item_id"] is None
    version = request["version"]
    listed = api_client.get("/api/v1/purchase-requests", headers=worker)
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"][0]["id"] == request["id"]
    fetched = api_client.get(f"/api/v1/purchase-requests/{request['id']}", headers=approver)
    assert fetched.status_code == 200, fetched.text

    bad = api_client.post(
        f"/api/v1/purchase-requests/{request['id']}/convert",
        headers=with_fresh_idempotency(manager),
        json={
            "expected_version": version,
            "supplier_id": str(supplier_id),
            "po_number": "PO-TOO-EARLY",
            "converted_at": datetime.now(tz=UTC).isoformat(),
            "line_pricing": [
                {
                    "item_id": str(item_id),
                    "line_number": 1,
                    "unit_cost": "1.50",
                    "currency": "USD",
                }
            ],
        },
    )
    assert bad.status_code == 409, bad.text

    approved = api_client.post(
        f"/api/v1/purchase-requests/{request['id']}/approve",
        headers=with_fresh_idempotency(approver),
        json={
            "expected_version": version,
            "decided_at": datetime.now(tz=UTC).isoformat(),
        },
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    new_version = approved.json()["version"]

    stale = api_client.post(
        f"/api/v1/purchase-requests/{request['id']}/approve",
        headers=with_fresh_idempotency(approver),
        json={
            "expected_version": version,
            "decided_at": datetime.now(tz=UTC).isoformat(),
        },
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["error_code"] == "STALE_VERSION"

    wrong_product = api_client.post(
        f"/api/v1/purchase-requests/{request['id']}/convert",
        headers=with_fresh_idempotency(manager),
        json={
            "expected_version": new_version,
            "supplier_id": str(supplier_id),
            "po_number": "PO-WRONG-ITEM",
            "converted_at": datetime.now(tz=UTC).isoformat(),
            "line_pricing": [
                {
                    "item_id": str(uuid.uuid4()),
                    "line_number": 1,
                    "unit_cost": "1.50",
                    "currency": "USD",
                }
            ],
        },
    )
    assert wrong_product.status_code in {404, 409, 422}, wrong_product.text

    converted = api_client.post(
        f"/api/v1/purchase-requests/{request['id']}/convert",
        headers=with_fresh_idempotency(manager),
        json={
            "expected_version": new_version,
            "supplier_id": str(supplier_id),
            "po_number": "PO-FROM-REQ-1",
            "converted_at": datetime.now(tz=UTC).isoformat(),
            "line_pricing": [
                {
                    "item_id": str(item_id),
                    "line_number": 1,
                    "unit_cost": "1.50",
                    "currency": "USD",
                }
            ],
        },
    )
    assert converted.status_code == 200, converted.text
    body = converted.json()
    assert body["status"] == "converted"
    assert body["purchase_order_id"] is not None

    cancel_po = api_client.post(
        f"/api/v1/procurement/purchase-orders/{body['purchase_order_id']}/cancel",
        headers=with_fresh_idempotency(manager),
        json={"cancelled_at": datetime.now(tz=UTC).isoformat()},
    )
    assert cancel_po.status_code == 200, cancel_po.text
    assert cancel_po.json()["status"] == "CANCELLED"
