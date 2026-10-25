from __future__ import annotations

import base64
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_LEDGER_WRITER
from piggies_vetpharma_track.domain.procurement.attachment import MAX_ATTACHMENT_BYTES
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
from support.password_session import access_token

PASSWORD = "CorrectHorseBatteryStaple1!"
PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"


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


def _seed(engine: Engine) -> tuple[str, dict[str, uuid.UUID]]:
    """Tenant with a ledger-writer manager and a role-less viewer on one site."""
    hasher = Argon2PasswordHasher()
    ids = {
        name: uuid.uuid4() for name in ("tenant", "manager", "viewer", "site", "role", "product", "item", "supplier")
    }
    slug = f"att-{ids['tenant'].hex[:8]}"
    params = {"tenant_id": ids["tenant"]}
    user_sql = """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, :email, :email, false, :password_hash)
                """
    statements: list[tuple[str, dict[str, object]]] = [
        ("INSERT INTO tenant (id, name, slug, is_active) VALUES (:tenant_id, :slug, :slug, true)", {"slug": slug}),
        *(
            (user_sql, {"id": ids[user], "email": f"{user}@ex.test", "password_hash": hasher.hash(PASSWORD)})
            for user in ("manager", "viewer")
        ),
        (
            "INSERT INTO site (tenant_id, id, code, name, timezone, is_active) "
            "VALUES (:tenant_id, :id, 'SITE1', 'Site One', 'UTC', true)",
            {"id": ids["site"]},
        ),
        (
            "INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :code)",
            {"id": ids["role"], "code": ROLE_LEDGER_WRITER},
        ),
        (
            "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) "
            "VALUES (:tenant_id, :user_id, :role_id, :site_id)",
            {"user_id": ids["manager"], "role_id": ids["role"], "site_id": ids["site"]},
        ),
        (
            "INSERT INTO reference_product (tenant_id, id, code, name, item_class, base_uom, is_active) "
            "VALUES (:tenant_id, :id, 'PROD1', 'Product One', 'supply', 'kg', true)",
            {"id": ids["product"]},
        ),
        (
            "INSERT INTO inventory_item "
            "(tenant_id, id, code, name, item_class, base_uom, is_active, reference_product_id) "
            "VALUES (:tenant_id, :id, 'ITEM1', 'Item One', 'supply', 'kg', true, :product_id)",
            {"id": ids["item"], "product_id": ids["product"]},
        ),
        (
            "INSERT INTO supplier (tenant_id, id, code, name, is_active) "
            "VALUES (:tenant_id, :id, 'SUP1', 'Supplier One', true)",
            {"id": ids["supplier"]},
        ),
    ]
    with engine.begin() as conn:
        for sql, extra in statements:
            conn.execute(text(sql), {**params, **extra})
    return slug, ids


def _login(client: TestClient, slug: str, user: str) -> dict[str, str]:
    return bearer_headers(access_token(client, tenant_slug=slug, email=f"{user}@ex.test", password=PASSWORD))


def _create_po(client: TestClient, headers: dict[str, str], ids: dict[str, uuid.UUID]) -> str:
    response = client.post(
        "/api/v1/procurement/purchase-orders",
        headers=with_fresh_idempotency(headers),
        json={
            "supplier_id": str(ids["supplier"]),
            "destination_site_id": str(ids["site"]),
            "po_number": "PO-ATT-1",
            "supplier_invoice_ref": "BIO 20267",
            "lines": [
                {
                    "item_id": str(ids["item"]),
                    "line_number": 1,
                    "qty_ordered": "10",
                    "qty_uom": "kg",
                    "unit_cost": "1.50",
                    "currency": "USD",
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def test_upload_list_download_delete_receipts(api_client: TestClient, db_engine: Engine) -> None:
    slug, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager")
    po_id = _create_po(api_client, manager, ids)
    base = f"/api/v1/procurement/purchase-orders/{po_id}/attachments"

    upload_headers = with_fresh_idempotency(manager)
    body = {"filename": "C:\\fakepath\\BIO 20267.pdf", "content_base64": _b64(PDF)}
    pdf = api_client.post(base, headers=upload_headers, json=body)
    assert pdf.status_code == 201, pdf.text
    assert pdf.json()["filename"] == "BIO 20267.pdf"
    assert pdf.json()["content_type"] == "application/pdf"
    assert pdf.json()["size_bytes"] == len(PDF)

    replay = api_client.post(base, headers=upload_headers, json=body)
    assert replay.status_code == 201
    assert replay.json()["attachment_id"] == pdf.json()["attachment_id"]

    png = api_client.post(
        base,
        headers=with_fresh_idempotency(manager),
        json={"filename": "photo.png", "content_base64": _b64(PNG)},
    )
    assert png.status_code == 201, png.text

    listed = api_client.get(base, headers=manager)
    assert listed.status_code == 200
    assert [item["filename"] for item in listed.json()["items"]] == ["BIO 20267.pdf", "photo.png"]
    assert "content_base64" not in listed.json()["items"][0]

    downloaded = api_client.get(f"{base}/{pdf.json()['attachment_id']}", headers=manager)
    assert downloaded.status_code == 200
    assert base64.b64decode(downloaded.json()["content_base64"]) == PDF

    deleted = api_client.delete(f"{base}/{png.json()['attachment_id']}", headers=with_fresh_idempotency(manager))
    assert deleted.status_code == 200, deleted.text
    assert len(api_client.get(base, headers=manager).json()["items"]) == 1

    gone = api_client.get(f"{base}/{png.json()['attachment_id']}", headers=manager)
    assert gone.status_code == 404
    assert gone.json()["error"]["error_code"] == "ATTACHMENT_NOT_FOUND"


@pytest.mark.parametrize(
    "content_base64",
    [
        _b64(b"MZ\x90\x00 definitely not a receipt"),
        _b64(b"just some text"),
        "%%%not-base64%%%",
        _b64(PDF + b"\x00" * MAX_ATTACHMENT_BYTES),
    ],
)
def test_upload_rejects_disallowed_content(api_client: TestClient, db_engine: Engine, content_base64: str) -> None:
    slug, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager")
    po_id = _create_po(api_client, manager, ids)
    response = api_client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/attachments",
        headers=with_fresh_idempotency(manager),
        json={"filename": "receipt.pdf", "content_base64": content_base64},
    )
    assert response.status_code == 422, response.text


def test_upload_requires_site_ledger_write_and_existing_po(api_client: TestClient, db_engine: Engine) -> None:
    slug, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager")
    viewer = _login(api_client, slug, "viewer")
    po_id = _create_po(api_client, manager, ids)
    body = {"filename": "receipt.pdf", "content_base64": _b64(PDF)}

    forbidden = api_client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/attachments",
        headers=with_fresh_idempotency(viewer),
        json=body,
    )
    assert forbidden.status_code == 403, forbidden.text
    assert api_client.get("/api/v1/procurement/purchase-orders", headers=viewer).status_code == 403
    assert api_client.get(f"/api/v1/procurement/purchase-orders/{po_id}", headers=viewer).status_code == 403
    assert (
        api_client.get(
            f"/api/v1/procurement/purchase-orders/{po_id}/attachments",
            headers=viewer,
        ).status_code
        == 403
    )

    missing = api_client.post(
        f"/api/v1/procurement/purchase-orders/{uuid.uuid4()}/attachments",
        headers=with_fresh_idempotency(manager),
        json=body,
    )
    assert missing.status_code == 404, missing.text
