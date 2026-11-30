"""Receipt-import intake retains a PDF and writes no inventory facts."""

from __future__ import annotations

import base64
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_LEDGER_WRITER
from piggies_vetpharma_track.domain.receipt_intelligence.pdf_document import MAX_RECEIPT_PDF_BYTES
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
from support.password_session import access_token

ONE_PAGE_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >> endobj\n"
    b"trailer << /Root 1 0 R >>\n"
    b"%%EOF\n"
)

PASSWORD = "CorrectHorseBatteryStaple1!"
_FACT_TABLES = ("inventory_item", "purchase_order", "inventory_lot", "input_transaction")


@pytest.fixture
def auth_settings() -> Settings:
    return isolated_auth_settings()


@pytest.fixture
def api_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _count(engine: Engine, table: str) -> int:
    with engine.connect() as conn:
        value = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
    return int(value)


def _seed(engine: Engine) -> tuple[str, str, dict[str, uuid.UUID]]:
    """Two tenants. Tenant A has a manager, a viewer, two sites, and one supplier."""
    hasher = Argon2PasswordHasher()
    ids = {
        name: uuid.uuid4()
        for name in (
            "tenant",
            "other_tenant",
            "manager",
            "viewer",
            "other_manager",
            "site",
            "other_site",
            "role",
            "other_role",
            "barn",
            "other_barn",
            "foreign_barn",
            "supplier",
            "other_supplier",
        )
    }
    slug = f"ri-{ids['tenant'].hex[:8]}"
    other_slug = f"ri-{ids['other_tenant'].hex[:8]}"
    params = {"tenant_id": ids["tenant"]}
    user_sql = """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, :email, :email, false, :password_hash)
                """
    statements: list[tuple[str, dict[str, object]]] = [
        (
            "INSERT INTO tenant (id, name, slug, is_active) VALUES (:tenant_id, :slug, :slug, true)",
            {"slug": slug},
        ),
        (
            "INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :slug, :slug, true)",
            {"id": ids["other_tenant"], "slug": other_slug},
        ),
        *(
            (
                user_sql,
                {"id": ids[user], "email": f"{user}@ex.test", "password_hash": hasher.hash(PASSWORD)},
            )
            for user in ("manager", "viewer")
        ),
        (
            user_sql.replace(":tenant_id", ":other_tenant"),
            {
                "other_tenant": ids["other_tenant"],
                "id": ids["other_manager"],
                "email": "other_manager@ex.test",
                "password_hash": hasher.hash(PASSWORD),
            },
        ),
        (
            "INSERT INTO site (tenant_id, id, code, name, timezone, is_active) "
            "VALUES (:tenant_id, :id, 'SITE1', 'Site One', 'UTC', true)",
            {"id": ids["site"]},
        ),
        (
            "INSERT INTO site (tenant_id, id, code, name, timezone, is_active) "
            "VALUES (:tenant_id, :id, 'SITE2', 'Site Two', 'UTC', true)",
            {"id": ids["other_site"]},
        ),
        (
            "INSERT INTO site (tenant_id, id, code, name, timezone, is_active) "
            "VALUES (:tenant_id, :id, 'SITEB', 'Other Tenant Site', 'UTC', true)",
            {"tenant_id": ids["other_tenant"], "id": ids["foreign_barn"]},
        ),
        (
            "INSERT INTO barn (tenant_id, site_id, id, code, name, is_active) "
            "VALUES (:tenant_id, :site_id, :id, 'BARN1', 'Barn One', true)",
            {"site_id": ids["site"], "id": ids["barn"]},
        ),
        (
            "INSERT INTO barn (tenant_id, site_id, id, code, name, is_active) "
            "VALUES (:tenant_id, :site_id, :id, 'BARN2', 'Barn Two', true)",
            {"site_id": ids["other_site"], "id": ids["other_barn"]},
        ),
        (
            "INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :code)",
            {"id": ids["role"], "code": ROLE_LEDGER_WRITER},
        ),
        (
            "INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :code)",
            {"tenant_id": ids["other_tenant"], "id": ids["other_role"], "code": ROLE_LEDGER_WRITER},
        ),
        (
            "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) "
            "VALUES (:tenant_id, :user_id, :role_id, :site_id)",
            {"user_id": ids["manager"], "role_id": ids["role"], "site_id": ids["site"]},
        ),
        (
            "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) "
            "VALUES (:tenant_id, :user_id, :role_id, :site_id)",
            {
                "tenant_id": ids["other_tenant"],
                "user_id": ids["other_manager"],
                "role_id": ids["other_role"],
                "site_id": ids["foreign_barn"],
            },
        ),
        (
            "INSERT INTO supplier (tenant_id, id, code, name, is_active) "
            "VALUES (:tenant_id, :id, 'IVANAGRO', 'Ivanagro', true)",
            {"id": ids["supplier"]},
        ),
        (
            "INSERT INTO supplier (tenant_id, id, code, name, is_active) "
            "VALUES (:tenant_id, :id, 'IVANAGRO', 'Ivanagro', true)",
            {"tenant_id": ids["other_tenant"], "id": ids["other_supplier"]},
        ),
    ]
    with engine.begin() as conn:
        for sql, extra in statements:
            conn.execute(text(sql), {**params, **extra})
    return slug, other_slug, ids


def _login(client: TestClient, slug: str, email: str) -> dict[str, str]:
    return bearer_headers(access_token(client, tenant_slug=slug, email=email, password=PASSWORD))


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _create_body(ids: dict[str, uuid.UUID], *, barn: str = "barn", site: str = "site") -> dict[str, str]:
    return {
        "supplier_id": str(ids["supplier"]),
        "destination_site_id": str(ids[site]),
        "destination_barn_id": str(ids[barn]),
    }


def test_upload_retains_pdf_and_writes_no_inventory_facts(api_client: TestClient, db_engine: Engine) -> None:
    slug, other_slug, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager@ex.test")
    before = {table: _count(db_engine, table) for table in _FACT_TABLES}
    with db_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('public.supplier_product_alias')")).scalar_one() is None

    create_headers = with_fresh_idempotency(manager)
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=create_headers,
        json=_create_body(ids),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["state"] == "uploaded"
    assert body["document"] is None
    import_id = body["id"]

    replay = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=create_headers,
        json=_create_body(ids),
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["id"] == import_id

    document = {
        "filename": "C:\\fakepath\\FERI1889033.pdf",
        "content_base64": _b64(ONE_PAGE_PDF),
    }
    attach_headers = with_fresh_idempotency(manager)
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=attach_headers,
        json=document,
    )
    assert attached.status_code == 200, attached.text
    stored = attached.json()
    assert stored["state"] == "extracting"
    assert stored["extraction"]["status"] == "pending"
    assert stored["extraction"]["blocking_codes"] == []
    assert stored["extraction"]["page_artifact_count"] == 0
    assert stored["document"]["original_filename"] == "FERI1889033.pdf"
    assert stored["document"]["page_count"] == 1
    assert stored["document"]["byte_size"] == len(ONE_PAGE_PDF)
    assert stored["document"]["mime_type"] == "application/pdf"
    assert "content" not in stored["document"]
    assert "storage_key" not in stored["document"]

    again = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=attach_headers,
        json=document,
    )
    assert again.status_code == 200, again.text
    assert again.json()["document"]["bundle_id"] == stored["document"]["bundle_id"]

    loaded = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["document"]["sha256"] == stored["document"]["sha256"]

    after = {table: _count(db_engine, table) for table in _FACT_TABLES}
    assert after == before
    assert _count(db_engine, "receipt_import") == 1
    assert _count(db_engine, "receipt_document_bundle") == 1
    assert _count(db_engine, "receipt_extraction_run") == 1

    second = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    assert second.status_code == 201, second.text
    duplicate = api_client.put(
        f"/api/v1/procurement/receipt-imports/{second.json()['id']}/document",
        headers=with_fresh_idempotency(manager),
        json=document,
    )
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["error"]["error_code"] == "DUPLICATE_RECEIPT_DOCUMENT"
    assert duplicate.json()["error"]["details"]["receipt_import_id"] == import_id
    orphan = api_client.get(
        f"/api/v1/procurement/receipt-imports/{second.json()['id']}",
        headers=manager,
    )
    assert orphan.status_code == 404, orphan.text
    assert _count(db_engine, "receipt_document_bundle") == 1
    assert _count(db_engine, "purchase_order") == before["purchase_order"]

    conflict = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": "other.pdf", "content_base64": _b64(ONE_PAGE_PDF + b"\n% trailer\n")},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["error_code"] == "RECEIPT_IMPORT_STATE_CONFLICT"

    viewer = _login(api_client, slug, "viewer@ex.test")
    forbidden = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(viewer),
        json=_create_body(ids),
    )
    assert forbidden.status_code == 403, forbidden.text

    mismatch = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids, barn="other_barn", site="site"),
    )
    assert mismatch.status_code == 422, mismatch.text
    assert mismatch.json()["error"]["error_code"] == "RECEIPT_DESTINATION_MISMATCH"

    outsider = _login(api_client, other_slug, "other_manager@ex.test")
    hidden = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=outsider)
    assert hidden.status_code == 404, hidden.text

    not_pdf = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    assert not_pdf.status_code == 201
    rejected = api_client.put(
        f"/api/v1/procurement/receipt-imports/{not_pdf.json()['id']}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": "scan.png", "content_base64": _b64(b"\x89PNG\r\n\x1a\n%%EOF")},
    )
    assert rejected.status_code == 422
    assert rejected.json()["error"]["error_code"] == "RECEIPT_PDF_INVALID"
    invalid_draft = api_client.get(
        f"/api/v1/procurement/receipt-imports/{not_pdf.json()['id']}",
        headers=manager,
    )
    assert invalid_draft.status_code == 404
    assert len(ONE_PAGE_PDF) < MAX_RECEIPT_PDF_BYTES

    content = api_client.get(
        f"/api/v1/procurement/receipt-imports/{import_id}/document/content",
        headers=manager,
    )
    assert content.status_code == 200, content.text
    assert content.json()["content_base64"]
    assert "storage_key" not in content.json()
    hidden_content = api_client.get(
        f"/api/v1/procurement/receipt-imports/{import_id}/document/content",
        headers=outsider,
    )
    assert hidden_content.status_code == 404

    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE receipt_import SET state = 'needs_review' WHERE id = :id"),
            {"id": import_id},
        )

    feedback = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/ai-assist/feedback",
        headers=with_fresh_idempotency(manager),
        json={
            "line_index": 0,
            "page_number": 1,
            "raw_text": "Ibuprofeno 500mg",
            "kind_shown": "merchandise",
            "vote": "up",
            "assist_source": "kev",
        },
    )
    assert feedback.status_code == 200, feedback.text
    assert _count(db_engine, "receipt_ai_assist_feedback") == 1

    cancel_extracting = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/cancel",
        headers=with_fresh_idempotency(manager),
    )
    assert cancel_extracting.status_code == 200, cancel_extracting.text
    assert cancel_extracting.json()["state"] == "cancelled"
    after_cancel = api_client.get(
        f"/api/v1/procurement/receipt-imports/{import_id}",
        headers=manager,
    )
    assert after_cancel.status_code == 404
    assert _count(db_engine, "receipt_document_bundle") == 0
    assert _count(db_engine, "receipt_import") == 0
    assert _count(db_engine, "receipt_ai_assist_feedback") == 1
    with db_engine.connect() as conn:
        detached = conn.execute(
            text("SELECT receipt_import_id FROM receipt_ai_assist_feedback LIMIT 1"),
        ).scalar_one()
    assert detached is None

    archived = api_client.get(
        "/api/v1/procurement/receipt-ai-assist/detached-feedback",
        headers=manager,
    )
    assert archived.status_code == 200, archived.text
    archived_body = archived.json()
    assert archived_body["next_cursor"] is None
    items = archived_body["items"]
    assert len(items) == 1
    assert items[0]["receipt_import_id"] is None
    assert items[0]["source_receipt_import_id"] == import_id
    assert items[0]["vote"] == "up"
    feedback_id = items[0]["id"]

    patched = api_client.patch(
        f"/api/v1/procurement/receipt-ai-assist/detached-feedback/{feedback_id}",
        headers=with_fresh_idempotency(manager),
        json={"vote": "down", "reason": "should_be_noise", "parser_miss": True},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["vote"] == "down"
    assert patched.json()["reason"] == "should_be_noise"
    assert patched.json()["parser_miss"] is True

    viewer_patch = api_client.patch(
        f"/api/v1/procurement/receipt-ai-assist/detached-feedback/{feedback_id}",
        headers=with_fresh_idempotency(viewer),
        json={"vote": "up"},
    )
    assert viewer_patch.status_code == 403, viewer_patch.text

    viewer_archived = api_client.get(
        "/api/v1/procurement/receipt-ai-assist/detached-feedback",
        headers=viewer,
    )
    assert viewer_archived.status_code == 403, viewer_archived.text

    export_forbidden = api_client.get(
        "/api/v1/procurement/receipt-ai-assist/detached-feedback/export",
        headers=manager,
    )
    assert export_forbidden.status_code == 403, export_forbidden.text
