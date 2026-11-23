"""API + Postgres integration tests for Feed Mill Phase 2 (receipt extraction, provisioning, and bin selection)."""

from __future__ import annotations

import base64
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
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.infrastructure.workers.receipt_extraction import (
    run_receipt_extraction_for_tenant,
)
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
from support.password_session import access_token
from support.receipt_pdf_fixture import pdf_pages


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
        for code in (ROLE_DISPATCH, ROLE_TENANT_ADMIN):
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
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as session:
        session.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": str(tenant_id)})
        SqlAlchemyUomCatalogRepository(session).seed_defaults(tenant_id=tenant_id)
        session.commit()
    return tenant_id, site_id


def test_feed_receipt_intake_extraction_provisioning_and_mode_filtered_bins(
    auth_client: TestClient,
    auth_settings: Settings,
    db_engine: Engine,
) -> None:
    tenant_id, site_id = _seed_tenant_operator(
        db_engine,
        tenant_slug="fm-p2",
        email="p2@fm.test",
        password="s3cret-password",
    )
    token = access_token(
        auth_client,
        tenant_slug="fm-p2",
        email="p2@fm.test",
        password="s3cret-password",
    )

    # Barn 1 inherits site 'both', Barn 2 overrides to 'sacks'.
    # Create sack_storage + hopper in Barn 1, sack_storage in Barn 2.
    barn1_id = auth_client.post(
        "/api/v1/locations/barns",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"site_id": str(site_id), "code": "BARN-BOTH", "name": "Barn Both"},
    ).json()["id"]
    pen1_id = auth_client.post(
        "/api/v1/locations/pens",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"barn_id": barn1_id, "code": "PEN-1", "name": "Pen 1"},
    ).json()["id"]
    sack_bin_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen1_id, "code": "BODEGA-1", "name": "Sack Warehouse", "storage_kind": "sack_storage"},
    ).json()["id"]
    hopper_bin_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen1_id,
            "code": "TOLVA-1",
            "name": "Hopper One",
            "storage_kind": "hopper",
            "capacity_quantity": "3000",
            "capacity_uom": "kg",
        },
    ).json()["id"]

    barn2_id = auth_client.post(
        "/api/v1/locations/barns",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "site_id": str(site_id),
            "code": "BARN-SACKS",
            "name": "Barn Sacks Only",
            "feed_storage_mode": "sacks",
        },
    ).json()["id"]
    pen2_id = auth_client.post(
        "/api/v1/locations/pens",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"barn_id": barn2_id, "code": "PEN-2", "name": "Pen 2"},
    ).json()["id"]
    barn2_sack_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen2_id, "code": "BODEGA-2", "name": "Barn 2 Sacks", "storage_kind": "sack_storage"},
    ).json()["id"]

    supplier_id = auth_client.post(
        "/api/v1/procurement/suppliers",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "SUP-FEED-P2", "name": "Alimentos Porcinos S.A."},
    ).json()["id"]

    # Reject selecting a bin belonging to another barn on import create.
    bad_dest = auth_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "supplier_id": supplier_id,
            "destination_site_id": str(site_id),
            "destination_barn_id": barn2_id,
            "intake_context": "feed_mill",
            "destination_bin_id": hopper_bin_id,
        },
    )
    assert bad_dest.status_code == 422

    # Open feed_mill receipt import targeting Barn 1's sack warehouse bin (non-default order than hopper).
    imp_resp = auth_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "supplier_id": supplier_id,
            "destination_site_id": str(site_id),
            "destination_barn_id": barn1_id,
            "intake_context": "feed_mill",
            "destination_bin_id": sack_bin_id,
        },
    )
    assert imp_resp.status_code == 201
    import_body = imp_resp.json()
    import_id = import_body["id"]
    assert import_body["intake_context"] == "feed_mill"
    assert import_body["destination_bin_id"] == sack_bin_id

    # Eligible bins endpoint filters by barn/site feed storage mode.
    eligible_barn2 = auth_client.get(
        f"/api/v1/procurement/receipt-imports/{import_id}/eligible-bins",
        headers=bearer_headers(token),
        params={"barn_id": barn2_id},
    )
    assert eligible_barn2.status_code == 200
    b2_items = eligible_barn2.json()["items"]
    assert [row["bin_id"] for row in b2_items] == [barn2_sack_id]
    assert b2_items[0]["effective_feed_storage_mode"] == "sacks"

    # Attach PDF with two feed sack lines (kg & lb) and extract.
    pdf_bytes = pdf_pages(
        [
            "ALIMENTOS PORCINOS S.A. NIT 900111222-3\n"
            "FACTURA ELECTRONICA DE VENTA No: FE-8821\n"
            "Fecha factura: 2026-11-10\n"
            "1 LECHON 50 BTO X 40 KG 20 BTO 80.000,00 1.600.000,00\n"
            "2 GESTACION MADRES SACO X 50 LB 10 90.000,00 900.000,00\n"
            "SUBTOTAL 2.500.000,00\n"
            "TOTAL 2.500.000,00\n"
        ]
    )
    att = auth_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"filename": "feed_invoice.pdf", "content_base64": base64.b64encode(pdf_bytes).decode("ascii")},
    )
    assert att.status_code == 200

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as worker_session:
        processed = run_receipt_extraction_for_tenant(
            session=worker_session,
            tenant_id=tenant_id,
            receipt_import_id=uuid.UUID(import_id),
            settings=auth_settings,
        )
        assert processed == 1

    got_imp = auth_client.get(
        f"/api/v1/procurement/receipt-imports/{import_id}",
        headers=bearer_headers(token),
    )
    assert got_imp.status_code == 200
    ai_lines = got_imp.json()["extraction"]["ai_assist"]["lines"]
    assert len(ai_lines) == 2
    assert ai_lines[0]["kind"] == "merchandise_item"
    assert ai_lines[0]["suggested_item_class"] == "feed_ingredient"
    assert ai_lines[0]["suggested_uom"] == "sack"
    assert Decimal(ai_lines[0]["suggested_sack_weight"]) == Decimal("40")
    assert ai_lines[1]["suggested_item_class"] == "feed_ingredient"
    assert ai_lines[1]["suggested_uom"] == "sack"
    assert Decimal(ai_lines[1]["suggested_sack_weight"]) == Decimal("50")

    # Zero ledger rows or POs exist before human provisioning / PO opening.
    with db_engine.connect() as conn:
        ledger_cnt = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tid"),
            {"tid": tenant_id},
        ).scalar_one()
        po_cnt = conn.execute(
            text("SELECT count(*) FROM purchase_order WHERE tenant_id = :tid"),
            {"tid": tenant_id},
        ).scalar_one()
        assert ledger_cnt == 0
        assert po_cnt == 0

    # Provision line 0 with explicit bulk_density=0.62, then provision remaining line 1 automatically.
    prov0 = auth_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/catalog-lines",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"line_index": 0, "bulk_density": "0.62"},
    )
    assert prov0.status_code == 200
    assert prov0.json()["products_created"] == 1
    assert prov0.json()["items_created"] == 1

    prov_rest = auth_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/catalog-lines",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={},
    )
    assert prov_rest.status_code == 200
    assert prov_rest.json()["products_created"] == 1
    assert prov_rest.json()["items_created"] == 1

    # Verify provisioned catalog rows in items list: feed_ingredient, kg, sack_weight 40 and 50 lb -> 22.679618 kg.
    items_resp = auth_client.get("/api/v1/items", headers=bearer_headers(token)).json()["items"]
    by_name = {row["name"]: row for row in items_resp}
    lechon_item = by_name["LECHON 50 BTO X 40 KG"]
    assert lechon_item["item_class"] == "feed_ingredient"
    assert lechon_item["base_uom"] == "kg"
    assert Decimal(lechon_item["sack_weight"]) == Decimal("40")
    assert Decimal(lechon_item["bulk_density"]) == Decimal("0.62")

    gest_item = by_name["GESTACION MADRES SACO X 50 LB"]
    assert gest_item["item_class"] == "feed_ingredient"
    assert gest_item["base_uom"] == "kg"
    assert Decimal(gest_item["sack_weight"]) == Decimal("22.679618")

    # Open draft PO from the receipt import; verify qty_uom='sack' on lines and still zero ledger writes.
    draft_resp = auth_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order",
        headers=with_fresh_idempotency(bearer_headers(token)),
    )
    assert draft_resp.status_code == 200, draft_resp.text
    assert draft_resp.json()["created"] is True
    po_id = draft_resp.json()["purchase_order_id"]
    draft_lines = draft_resp.json()["lines"]
    assert [line["qty_uom"] for line in draft_lines] == ["sack", "sack"]
    assert [line["included"] for line in draft_lines] == [True, True]

    # Disable manual receive step and confirm PO -> auto-receive uses destination_bin_id and converts sacks -> kg.
    assert (
        auth_client.patch(
            "/api/v1/tenant/settings",
            headers=bearer_headers(token),
            json={"procurement_receive_enabled": False},
        ).status_code
        == 200
    )
    confirm = auth_client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/confirm",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={},
    )
    assert confirm.status_code == 200

    with db_engine.connect() as conn:
        txns = conn.execute(
            text(
                "SELECT bin_id, quantity, quantity_uom, entered_quantity, entered_uom, conversion_factor, unit_cost "
                "FROM input_transaction WHERE tenant_id = :tid ORDER BY quantity DESC"
            ),
            {"tid": tenant_id},
        ).all()
        assert len(txns) == 2
        assert all(str(row.bin_id) == sack_bin_id for row in txns)
        assert Decimal(txns[0].quantity) == Decimal("800")
        assert txns[0].quantity_uom == "kg"
        assert Decimal(txns[0].entered_quantity) == Decimal("20")
        assert txns[0].entered_uom == "sack"
        assert Decimal(txns[0].conversion_factor) == Decimal("40")
        assert Decimal(txns[0].unit_cost) == Decimal("2000")

        assert Decimal(txns[1].quantity) == Decimal("226.796180")
        assert txns[1].entered_uom == "sack"
        assert Decimal(txns[1].entered_quantity) == Decimal("10")
