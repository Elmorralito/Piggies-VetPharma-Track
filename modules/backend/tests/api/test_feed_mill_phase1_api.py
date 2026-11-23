"""API + Postgres integration tests for Feed Mill Phase 1."""

from __future__ import annotations

import uuid
from decimal import Decimal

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


def _seed_tenant_operator(
    engine: Engine,
    *,
    tenant_slug: str,
    email: str,
    password: str,
    with_admin: bool = True,
) -> tuple[uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tenant (id, name, slug, is_active, pen_bin_hierarchy_enabled) "
                "VALUES (:id, :name, :slug, true, true)"
            ),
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
                "display_name": "Operator",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'HQ', 'HQ')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        role_codes = [ROLE_DISPATCH]
        if with_admin:
            role_codes.append(ROLE_TENANT_ADMIN)
        for code in role_codes:
            role_id = uuid.uuid4()
            conn.execute(
                text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
                {"tenant_id": tenant_id, "id": role_id, "code": code, "name": code},
            )
            conn.execute(
                text(
                    "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) "
                    "VALUES (:tenant_id, :user_id, :role_id, :site_id)"
                ),
                {"tenant_id": tenant_id, "user_id": user_id, "role_id": role_id, "site_id": site_id},
            )
    return tenant_id, site_id


def test_tenant_feed_weight_uom_setting_and_validation(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    _seed_tenant_operator(
        db_engine,
        tenant_slug="fm-settings",
        email="admin@fm.test",
        password="s3cret-password",
    )
    token = access_token(
        auth_client,
        tenant_slug="fm-settings",
        email="admin@fm.test",
        password="s3cret-password",
    )

    got = auth_client.get("/api/v1/tenant/settings", headers=bearer_headers(token))
    assert got.status_code == 200
    assert got.json()["feed_weight_uom"] == "kg"

    bad_vol = auth_client.patch(
        "/api/v1/tenant/settings",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"feed_weight_uom": "L"},
    )
    assert bad_vol.status_code == 422
    assert bad_vol.json()["error"]["error_code"] == "FEED_WEIGHT_UOM_INVALID"

    updated = auth_client.patch(
        "/api/v1/tenant/settings",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"feed_weight_uom": "lb"},
    )
    assert updated.status_code == 200
    assert updated.json()["feed_weight_uom"] == "lb"


def test_site_barn_storage_mode_inheritance_and_bin_constraints(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    _seed_tenant_operator(
        db_engine,
        tenant_slug="fm-locs",
        email="ops@fm.test",
        password="s3cret-password",
    )
    token = access_token(
        auth_client,
        tenant_slug="fm-locs",
        email="ops@fm.test",
        password="s3cret-password",
    )

    site_resp = auth_client.post(
        "/api/v1/locations/sites",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "FARM-1", "name": "Farm 1", "feed_storage_mode": "sacks"},
    )
    assert site_resp.status_code == 201
    site_id = site_resp.json()["id"]
    assert site_resp.json()["feed_storage_mode"] == "sacks"

    barn_resp = auth_client.post(
        "/api/v1/locations/barns",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"site_id": site_id, "code": "BARN-A", "name": "Barn A"},
    )
    assert barn_resp.status_code == 201
    barn_id = barn_resp.json()["id"]
    assert barn_resp.json()["feed_storage_mode"] is None
    assert barn_resp.json()["feed_storage_mode_inherited"] is True
    assert barn_resp.json()["effective_feed_storage_mode"] == "sacks"

    pen_resp = auth_client.post(
        "/api/v1/locations/pens",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"barn_id": barn_id, "code": "PEN-1", "name": "Pen 1"},
    )
    assert pen_resp.status_code == 201
    pen_id = pen_resp.json()["id"]

    # Hopper disallowed under sacks-only mode.
    hopper_blocked = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen_id,
            "code": "HOP-1",
            "name": "Hopper 1",
            "storage_kind": "hopper",
            "capacity_quantity": "4000",
            "capacity_uom": "L",
        },
    )
    assert hopper_blocked.status_code == 422
    assert hopper_blocked.json()["error"]["error_code"] == "STORAGE_MODE_BIN_CONFLICT"

    # Override barn to both -> allows sack_storage + hopper.
    barn_patch = auth_client.patch(
        f"/api/v1/locations/barns/{barn_id}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "BARN-A", "name": "Barn A", "feed_storage_mode": "both"},
    )
    assert barn_patch.status_code == 200
    assert barn_patch.json()["effective_feed_storage_mode"] == "both"
    assert barn_patch.json()["feed_storage_mode_inherited"] is False

    # Hopper without capacity or non-mass/volume unit fails closed.
    hopper_no_cap = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen_id, "code": "HOP-1", "name": "Hopper 1", "storage_kind": "hopper"},
    )
    assert hopper_no_cap.status_code == 422
    assert hopper_no_cap.json()["error"]["error_code"] == "HOPPER_CAPACITY_REQUIRED"

    hopper_bad_uom = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen_id,
            "code": "HOP-1",
            "name": "Hopper 1",
            "storage_kind": "hopper",
            "capacity_quantity": "10",
            "capacity_uom": "ea",
        },
    )
    assert hopper_bad_uom.status_code == 422
    assert hopper_bad_uom.json()["error"]["error_code"] == "HOPPER_CAPACITY_REQUIRED"

    hopper_ok = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen_id,
            "code": "HOP-1",
            "name": "Hopper 1",
            "storage_kind": "hopper",
            "capacity_quantity": "4000",
            "capacity_uom": "L",
        },
    )
    assert hopper_ok.status_code == 201
    hopper_id = hopper_ok.json()["id"]
    assert hopper_ok.json()["storage_kind"] == "hopper"

    # Switching barn back to sacks while hopper is active is blocked.
    conflict = auth_client.patch(
        f"/api/v1/locations/barns/{barn_id}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "BARN-A", "name": "Barn A", "feed_storage_mode": "sacks"},
    )
    assert conflict.status_code == 422
    assert conflict.json()["error"]["error_code"] == "STORAGE_MODE_BIN_CONFLICT"

    # Deactivate hopper, then clear override (null inherits site 'sacks').
    deact = auth_client.post(
        f"/api/v1/locations/bins/{hopper_id}/deactivate",
        headers=with_fresh_idempotency(bearer_headers(token)),
    )
    assert deact.status_code == 200

    cleared = auth_client.patch(
        f"/api/v1/locations/barns/{barn_id}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "BARN-A", "name": "Barn A", "feed_storage_mode": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["feed_storage_mode"] is None
    assert cleared.json()["feed_storage_mode_inherited"] is True
    assert cleared.json()["effective_feed_storage_mode"] == "sacks"


def test_feed_receive_consume_count_conversions_and_hopper_immutability(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_id, site_id = _seed_tenant_operator(
        db_engine,
        tenant_slug="fm-flow",
        email="flow@fm.test",
        password="s3cret-password",
    )
    token = access_token(
        auth_client,
        tenant_slug="fm-flow",
        email="flow@fm.test",
        password="s3cret-password",
    )

    # Create barn + pen + sack_storage bin + volume hopper (L)
    barn_id = auth_client.post(
        "/api/v1/locations/barns",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"site_id": str(site_id), "code": "BARN-1", "name": "Barn 1"},
    ).json()["id"]
    pen_id = auth_client.post(
        "/api/v1/locations/pens",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"barn_id": barn_id, "code": "PEN-1", "name": "Pen 1"},
    ).json()["id"]
    sack_bin_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen_id,
            "code": "BODEGA-1",
            "name": "Sack Warehouse",
            "storage_kind": "sack_storage",
        },
    ).json()["id"]
    vol_hopper_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen_id,
            "code": "TOLVA-VOL",
            "name": "Volume Hopper",
            "storage_kind": "hopper",
            "capacity_quantity": "4000",
            "capacity_uom": "L",
        },
    ).json()["id"]

    # Create feed reference product with bulk_density=0.62 kg/L and item with sack_weight=40 kg.
    prod_resp = auth_client.post(
        "/api/v1/products",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "code": "LECHON-50",
            "name": "Lechón 50",
            "item_class": "feed_ingredient",
            "base_uom": "kg",
            "bulk_density": "0.62",
        },
    )
    assert prod_resp.status_code == 201
    product_id = prod_resp.json()["id"]
    assert Decimal(prod_resp.json()["bulk_density"]) == Decimal("0.62")

    item_resp = auth_client.post(
        "/api/v1/items",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "reference_product_id": product_id,
            "code": "LECHON-50-40KG",
            "name": "Lechón 50 Bulto 40kg",
            "sack_weight": "40",
        },
    )
    assert item_resp.status_code == 201
    item_id = item_resp.json()["id"]
    assert Decimal(item_resp.json()["sack_weight"]) == Decimal("40")
    assert Decimal(item_resp.json()["bulk_density"]) == Decimal("0.62")

    # Supplier + confirmed PO with two lines (sack warehouse & volume hopper).
    supplier_id = auth_client.post(
        "/api/v1/procurement/suppliers",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "SUP-FEED", "name": "Feed Supplier"},
    ).json()["id"]
    po_resp = auth_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "supplier_id": supplier_id,
            "destination_site_id": str(site_id),
            "po_number": "PO-FEED-001",
            "lines": [
                {
                    "item_id": item_id,
                    "line_number": 1,
                    "qty_ordered": "2000",
                    "qty_uom": "kg",
                    "unit_cost": "2000",
                    "currency": "COP",
                },
                {
                    "item_id": item_id,
                    "line_number": 2,
                    "qty_ordered": "1600",
                    "qty_uom": "kg",
                    "unit_cost": "2000",
                    "currency": "COP",
                },
            ],
        },
    )
    assert po_resp.status_code == 201
    po_id = po_resp.json()["id"]
    line_1_id = po_resp.json()["lines"][0]["line_id"]
    line_2_id = po_resp.json()["lines"][1]["line_id"]

    # Disable auto-receive so we explicitly receive into sack_bin and vol_hopper.
    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"procurement_receive_enabled": True},
    )
    confirm = auth_client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/confirm",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={},
    )
    assert confirm.status_code == 200

    # Receive 50 sacks at 80000 COP/sack -> 2000 kg at 2000 COP/kg in sack_bin.
    rec1 = auth_client.post(
        "/api/v1/procurement/receive-line",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "purchase_order_line_id": line_1_id,
            "bin_id": sack_bin_id,
            "quantity": "50",
            "qty_uom": "sack",
            "unit_cost": "80000",
            "currency": "COP",
            "lot_code": "LOT-SACK-1",
        },
    )
    assert rec1.status_code == 201

    # Receive 1600 kg into volume hopper (allowed for receive).
    rec2 = auth_client.post(
        "/api/v1/procurement/receive-line",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "purchase_order_line_id": line_2_id,
            "bin_id": vol_hopper_id,
            "quantity": "1600",
            "qty_uom": "kg",
            "unit_cost": "2000",
            "currency": "COP",
            "lot_code": "LOT-VOL-1",
        },
    )
    assert rec2.status_code == 201

    # Hopper capacity_uom is now immutable because ledger rows exist.
    immutable = auth_client.patch(
        f"/api/v1/locations/bins/{vol_hopper_id}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "code": "TOLVA-VOL",
            "name": "Volume Hopper",
            "storage_kind": "hopper",
            "capacity_quantity": "3000",
            "capacity_uom": "kg",
        },
    )
    assert immutable.status_code == 422
    assert immutable.json()["error"]["error_code"] == "HOPPER_UNIT_IMMUTABLE"

    # Consume 3 sacks from sack_bin (-120 kg) and reject L from sack_bin.
    bad_sack_consume = auth_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"bin_id": sack_bin_id, "item_id": item_id, "quantity": "10", "quantity_uom": "L"},
    )
    assert bad_sack_consume.status_code == 422
    assert bad_sack_consume.json()["error"]["error_code"] == "BIN_ENTRY_UOM_MISMATCH"

    ok_sack_consume = auth_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"bin_id": sack_bin_id, "item_id": item_id, "quantity": "3", "quantity_uom": "sack"},
    )
    assert ok_sack_consume.status_code == 200
    assert ok_sack_consume.json()["legs"][0]["quantity"] == "-120.000000"

    # Volume hopper consume: rejects kg (must use fixed unit L), accepts 500 L -> -310 kg.
    bad_hopper_consume = auth_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"bin_id": vol_hopper_id, "item_id": item_id, "quantity": "100", "quantity_uom": "kg"},
    )
    assert bad_hopper_consume.status_code == 422
    assert bad_hopper_consume.json()["error"]["error_code"] == "BIN_ENTRY_UOM_MISMATCH"

    ok_hopper_consume = auth_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"bin_id": vol_hopper_id, "item_id": item_id, "quantity": "500", "quantity_uom": "L"},
    )
    assert ok_hopper_consume.status_code == 200
    assert ok_hopper_consume.json()["legs"][0]["quantity"] == "-310.000000"

    # Count on volume hopper: rejects kg, accepts 2000 L -> 1240 kg (expected 1290 kg, variance -50 kg).
    cnt_bad = auth_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "bin_id": vol_hopper_id,
            "lines": [{"item_id": item_id, "counted_qty": "1240", "quantity_uom": "kg"}],
        },
    )
    assert cnt_bad.status_code == 422
    assert cnt_bad.json()["error"]["error_code"] == "BIN_ENTRY_UOM_MISMATCH"

    cnt_ok = auth_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "bin_id": vol_hopper_id,
            "lines": [{"item_id": item_id, "counted_qty": "2000", "quantity_uom": "L"}],
        },
    )
    assert cnt_ok.status_code == 201
    line_out = cnt_ok.json()["count"]["lines"][0]
    assert line_out["counted_qty"] == "1240.000000"
    assert line_out["expected_qty"] == "1290.000000"
    assert line_out["variance"] == "-50.000000"

    # Verify ledger snapshot columns persisted in Postgres.
    with db_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT movement_type, quantity, quantity_uom, entered_quantity, entered_uom, conversion_factor "
                "FROM input_transaction WHERE tenant_id = :tid ORDER BY created_at ASC, id ASC"
            ),
            {"tid": tenant_id},
        ).all()
        assert len(rows) == 5
        # First receipt: 50 sack -> +2000 kg, factor 40
        assert (rows[0].movement_type, str(rows[0].quantity), rows[0].quantity_uom) == (
            "receipt",
            "2000.000000",
            "kg",
        )
        assert (str(rows[0].entered_quantity), rows[0].entered_uom, str(rows[0].conversion_factor)) == (
            "50.000000",
            "sack",
            "40.000000",
        )
        # Volume hopper consume: -500 L -> -310 kg, factor 0.62
        vol_consume = [r for r in rows if r.entered_uom == "L"][0]
        assert (str(vol_consume.quantity), str(vol_consume.entered_quantity), str(vol_consume.conversion_factor)) == (
            "-310.000000",
            "-500.000000",
            "0.620000",
        )

    # PATCH /api/v1/items/{id}: update and clear sack_weight on feed item; reject on medical item.
    patched_item = auth_client.patch(
        f"/api/v1/items/{item_id}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"sack_weight": "50"},
    )
    assert patched_item.status_code == 200
    assert Decimal(patched_item.json()["sack_weight"]) == Decimal("50")

    cleared_item = auth_client.patch(
        f"/api/v1/items/{item_id}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"clear_sack_weight": True},
    )
    assert cleared_item.status_code == 200
    assert cleared_item.json()["sack_weight"] is None

    # Restore sack_weight = 40 before testing auto-receive conversion.
    restored_item = auth_client.patch(
        f"/api/v1/items/{item_id}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"sack_weight": "40"},
    )
    assert restored_item.status_code == 200

    med_prod = auth_client.post(
        "/api/v1/products",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "code": "MED-01",
            "name": "Ivermectin 1%",
            "item_class": "medical_product",
            "base_uom": "ml",
            "medical": {
                "requires_vfd": False,
                "withdrawal_days": 14,
                "storage_condition": "ambient",
            },
        },
    )
    assert med_prod.status_code == 201
    med_item = auth_client.post(
        "/api/v1/items",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"reference_product_id": med_prod.json()["id"], "code": "MED-SKU"},
    )
    assert med_item.status_code == 201
    med_patch = auth_client.patch(
        f"/api/v1/items/{med_item.json()['id']}",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"sack_weight": "25"},
    )
    assert med_patch.status_code == 422
    assert med_patch.json()["error"]["error_code"] == "INVALID_FEED_ATTRIBUTES"

    # Auto-receive path (procurement_receive_enabled=False): confirming a 10 sack PO auto-receives 400 kg.
    auto_off = auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token),
        json={"procurement_receive_enabled": False},
    )
    assert auto_off.status_code == 200

    po2_resp = auth_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "po_number": "PO-FEED-AUTO-01",
            "supplier_id": supplier_id,
            "destination_site_id": str(site_id),
            "lines": [
                {
                    "line_number": 1,
                    "item_id": item_id,
                    "qty_ordered": "10",
                    "qty_uom": "sack",
                    "unit_cost": "50.00",
                    "currency": "USD",
                }
            ],
        },
    )
    assert po2_resp.status_code == 201
    po2_id = po2_resp.json()["id"]
    confirm2 = auth_client.post(
        f"/api/v1/procurement/purchase-orders/{po2_id}/confirm",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={},
    )
    assert confirm2.status_code == 200

    with db_engine.connect() as conn:
        auto_txn = conn.execute(
            text(
                "SELECT quantity, quantity_uom, entered_quantity, entered_uom, conversion_factor, unit_cost "
                "FROM input_transaction WHERE tenant_id = :tid ORDER BY created_at DESC, id DESC LIMIT 1"
            ),
            {"tid": tenant_id},
        ).one()
        assert str(auto_txn.quantity) == "400.000000"
        assert auto_txn.quantity_uom == "kg"
        assert str(auto_txn.entered_quantity) == "10.000000"
        assert auto_txn.entered_uom == "sack"
        assert str(auto_txn.conversion_factor) == "40.000000"
        assert str(auto_txn.unit_cost) == "1.250000"
