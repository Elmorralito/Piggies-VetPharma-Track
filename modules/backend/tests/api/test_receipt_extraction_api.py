"""Extraction worker stores evidence and writes no inventory facts."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from api.test_receipt_imports_api import (
    _FACT_TABLES,
    _b64,
    _count,
    _create_body,
    _login,
    _seed,
)
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.workers.receipt_extraction import (
    run_receipt_extraction_for_tenant,
)
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import with_fresh_idempotency
from support.receipt_pdf_fixture import pdf_pages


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


_HEADER = "CODIGO DESCRIPCION CANT"
_ONE = f"FACTURA No BIO 19997\n{_HEADER}\nWidget 2\nValor total 100"


def _upload(api_client: TestClient, engine: Engine, pages: list[str]) -> tuple[str, dict[str, str], str]:
    slug, _other, ids = _seed(engine)
    manager = _login(api_client, slug, "manager@ex.test")
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    assert created.status_code == 201, created.text
    import_id = created.json()["id"]
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": "invoice.pdf", "content_base64": _b64(pdf_pages(pages))},
    )
    assert attached.status_code == 200, attached.text
    assert attached.json()["state"] == "extracting"
    return import_id, manager, str(ids["tenant"])


def _drain(engine: Engine, tenant_id: str, **kwargs: object) -> int:
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        return run_receipt_extraction_for_tenant(
            session=session,
            tenant_id=uuid.UUID(tenant_id),
            **kwargs,  # type: ignore[arg-type]
        )
    finally:
        session.close()


def test_worker_lands_clean_parse_in_review_without_stock(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    before = {table: _count(db_engine, table) for table in _FACT_TABLES}
    import_id, manager, tenant_id = _upload(api_client, db_engine, [_ONE, f"{_HEADER}\ncontinued description"])
    assert _drain(db_engine, tenant_id) == 1
    loaded = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    assert loaded.status_code == 200, loaded.text
    body = loaded.json()
    assert body["state"] == "needs_review"
    assert body["extraction"]["status"] == "succeeded"
    assert body["extraction"]["input_method"] == "embedded_text"
    assert body["extraction"]["submission_blocked"] is False
    assert body["extraction"]["invoice_numbers"] == ["BIO19997"]
    assert body["extraction"]["page_artifact_count"] == 2
    assert {table: _count(db_engine, table) for table in _FACT_TABLES} == before
    assert _count(db_engine, "receipt_import") == 1
    assert _count(db_engine, "receipt_invoice_segment") == 1
    assert _count(db_engine, "receipt_table_segment") == 1

    replay = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/extract",
        headers=with_fresh_idempotency(manager),
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["state"] == "extracting"
    assert _count(db_engine, "receipt_extraction_run") == 2
    again = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/extract",
        headers=with_fresh_idempotency(manager),
    )
    assert again.status_code == 200, again.text
    assert _count(db_engine, "receipt_extraction_run") == 2


def test_ambiguous_invoice_boundary_blocks_and_creates_no_child_import(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    import_id, manager, tenant_id = _upload(
        api_client,
        db_engine,
        ["FACTURA No BIO 19997\nWidget 2", "FACTURA No FERI 1889033\nOther item 1"],
    )
    assert _drain(db_engine, tenant_id) == 1
    loaded = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    body = loaded.json()
    assert body["state"] == "needs_review"
    assert body["extraction"]["submission_blocked"] is True
    assert "SEGMENT_BOUNDARY_AMBIGUOUS" in body["extraction"]["blocking_codes"]
    assert _count(db_engine, "receipt_import") == 1
    assert _count(db_engine, "receipt_invoice_segment") == 1
    assert _count(db_engine, "purchase_order") == 0


def test_worker_failure_writes_no_facts(api_client: TestClient, db_engine: Engine) -> None:
    before = {table: _count(db_engine, table) for table in _FACT_TABLES}
    import_id, manager, tenant_id = _upload(api_client, db_engine, [_ONE])

    def boom(_pdf: bytes, _ocr: object, _reader: object) -> object:
        raise RuntimeError("parse failed")

    assert _drain(db_engine, tenant_id, extract=boom) == 1
    loaded = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    assert loaded.json()["state"] == "failed"
    assert loaded.json()["extraction"]["status"] == "failed"
    assert _count(db_engine, "receipt_page_artifact") == 0
    assert {table: _count(db_engine, table) for table in _FACT_TABLES} == before
