"""HTTP integration tests for multi-line Purchase Orders (Batch 4 Task 7)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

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
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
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


def _seed_admin_with_bin(engine: Engine, *, tenant_slug: str, email: str, password: str) -> tuple[uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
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
                VALUES (:t, :id, :email, 'Admin', 'Admin', false, :pw)
                """
            ),
            {"t": tenant_id, "id": user_id, "email": email, "pw": hasher.hash(password)},
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :c, :c)"),
            {"t": tenant_id, "id": role_id, "c": ROLE_TENANT_ADMIN},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S1', 'Site 1')"),
            {"t": tenant_id, "id": site_id},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :s, 'B1', 'Barn 1')"),
            {"t": tenant_id, "id": barn_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :b, 'P1', 'Pen 1')"),
            {"t": tenant_id, "id": pen_id, "b": barn_id},
        )
        conn.execute(
            text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :p, 'BIN1', 'Bin 1')"),
            {"t": tenant_id, "id": bin_id, "p": pen_id},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": user_id, "r": role_id, "s": site_id},
        )
    return site_id, bin_id


def test_multi_line_purchase_order_lifecycle(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    site_id, bin_id = _seed_admin_with_bin(
        db_engine,
        tenant_slug="multipo-tenant",
        email="buyer@multipo.test",
        password="s3cret-password",
    )
    token = access_token(
        auth_client,
        tenant_slug="multipo-tenant",
        email="buyer@multipo.test",
        password="s3cret-password",
    )
    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"procurement_receive_enabled": True},
    )
    sup_id = auth_client.post(
        "/api/v1/procurement/suppliers",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "SUP-ML", "name": "Multi Vendor"},
    ).json()["id"]

    prod1 = auth_client.post(
        "/api/v1/products",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "P-1", "name": "Supply One", "item_class": "supply", "base_uom": "ea"},
    ).json()["id"]
    prod2 = auth_client.post(
        "/api/v1/products",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "P-2", "name": "Supply Two", "item_class": "supply", "base_uom": "ml"},
    ).json()["id"]

    item1 = auth_client.post(
        "/api/v1/items",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "I-1", "name": "Syringe 5ml", "reference_product_id": prod1, "supplier_id": sup_id},
    ).json()["id"]
    item2 = auth_client.post(
        "/api/v1/items",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "I-2", "name": "Saline 500ml", "reference_product_id": prod2, "supplier_id": sup_id},
    ).json()["id"]

    dup = auth_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "supplier_id": sup_id,
            "destination_site_id": str(site_id),
            "po_number": "PO-DUP",
            "lines": [
                {
                    "item_id": item1,
                    "line_number": 1,
                    "qty_ordered": "5",
                    "qty_uom": "ea",
                    "unit_cost": "2",
                    "currency": "USD",
                },
                {
                    "item_id": item2,
                    "line_number": 1,
                    "qty_ordered": "10",
                    "qty_uom": "ml",
                    "unit_cost": "3",
                    "currency": "USD",
                },
            ],
        },
    )
    assert dup.status_code == 422

    created = auth_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "supplier_id": sup_id,
            "destination_site_id": str(site_id),
            "po_number": "PO-MULTI-1",
            "lines": [
                {
                    "item_id": item1,
                    "line_number": 1,
                    "qty_ordered": "10",
                    "qty_uom": "ea",
                    "unit_cost": "4.50",
                    "currency": "USD",
                },
                {
                    "item_id": item2,
                    "line_number": 2,
                    "qty_ordered": "250",
                    "qty_uom": "ml",
                    "unit_cost": "0.80",
                    "currency": "COP",
                },
            ],
        },
    )
    assert created.status_code == 201, created.text
    po = created.json()
    po_id = po["id"]
    assert len(po["lines"]) == 2
    assert [ln["line_number"] for ln in po["lines"]] == [1, 2]

    listed = auth_client.get(
        "/api/v1/procurement/purchase-orders",
        headers=bearer_headers(token),
        params={"include_lines": "true"},
    )
    assert listed.status_code == 200
    assert listed.json()["items"][0]["line_count"] == 2
    assert [ln["item_id"] for ln in listed.json()["items"][0]["lines"]] == [item1, item2]

    detail = auth_client.get(f"/api/v1/procurement/purchase-orders/{po_id}", headers=bearer_headers(token))
    assert detail.status_code == 200
    assert len(detail.json()["lines"]) == 2

    confirmed = auth_client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/confirm",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={},
    )
    assert confirmed.status_code == 200

    now_iso = datetime.now(tz=UTC).isoformat()
    line_ids = {ln["line_number"]: ln["line_id"] for ln in po["lines"]}
    for line_no, qty, uom, cost, cur, lot in (
        (1, "10", "ea", "4.50", "USD", "LOT-M1"),
        (2, "250", "ml", "0.80", "COP", "LOT-M2"),
    ):
        rec = auth_client.post(
            "/api/v1/procurement/receive-line",
            headers=with_fresh_idempotency(bearer_headers(token)),
            json={
                "purchase_order_line_id": line_ids[line_no],
                "bin_id": str(bin_id),
                "quantity": qty,
                "qty_uom": uom,
                "unit_cost": cost,
                "currency": cur,
                "lot_code": lot,
                "received_at": now_iso,
            },
        )
        assert rec.status_code == 201, rec.text

    after = auth_client.get(f"/api/v1/procurement/purchase-orders/{po_id}", headers=bearer_headers(token))
    assert after.status_code == 200
    assert after.json()["status"] == "FULLY_RECEIVED"
    assert [ln["line_status"] for ln in after.json()["lines"]] == ["FULLY_RECEIVED", "FULLY_RECEIVED"]
