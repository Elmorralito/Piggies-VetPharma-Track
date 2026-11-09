"""Extraction worker stores evidence and writes no inventory facts."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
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


_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "receipts"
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


def test_colanta_pdf_reads_through_the_worker_and_drafts_its_product(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """A real Colanta invoice: stored evidence reads clean and its product lands on one draft line."""
    slug, _other, ids = _seed(db_engine)
    product_id = uuid.uuid4()
    item_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO reference_product (tenant_id, id, code, name, item_class, base_uom, is_active) "
                "VALUES (:tenant_id, :id, 'CIRC', 'Vacuna Circumvent', 'supply', 'ea', true)"
            ),
            {"tenant_id": ids["tenant"], "id": product_id},
        )
        conn.execute(
            text(
                "INSERT INTO inventory_item ("
                "tenant_id, id, code, name, item_class, base_uom, is_active, reference_product_id, supplier_id"
                ") VALUES ("
                ":tenant_id, :id, 'CIRC', 'Vacuna Circumvent+Micop X 50 DS', 'supply', 'ea', true, "
                ":product_id, :supplier_id)"
            ),
            {
                "tenant_id": ids["tenant"],
                "id": item_id,
                "product_id": product_id,
                "supplier_id": ids["supplier"],
            },
        )
    manager = _login(api_client, slug, "manager@ex.test")
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    assert created.status_code == 201, created.text
    import_id = created.json()["id"]
    pdf = (_FIXTURES / "Medicamentos_1_-_Colanta.pdf").read_bytes()
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": "Medicamentos 1 - Colanta.pdf", "content_base64": _b64(pdf)},
    )
    assert attached.status_code == 200, attached.text
    assert _drain(db_engine, str(ids["tenant"])) == 1

    loaded = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    body = loaded.json()
    assert body["state"] == "needs_review"
    assert body["extraction"]["submission_blocked"] is False
    assert body["extraction"]["invoice_numbers"] == ["520A45090"]
    payable = [t["amount_text"] for t in body["extraction"]["totals"] if t["scope"] == "final_payable"]
    assert payable == ["897.340"]

    preview = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order", headers=manager)
    assert preview.status_code == 200, preview.text
    lines = preview.json()["lines"]
    assert len(lines) == 1
    assert lines[0]["description"] == "VACUNA CIRCUMVENT+MICOP X 50 DS MSD"
    assert lines[0]["included"] is True
    assert Decimal(str(lines[0]["quantity"])) == Decimal("4")
    assert Decimal(str(lines[0]["unit_cost"])) == Decimal("224335")


def _stored_ivanagro_discount(
    api_client: TestClient,
    db_engine: Engine,
    fixture: str = "Medicamentos_8_-_Ivanagro.pdf",
) -> tuple[dict, dict[str, str], str, str]:
    slug, _other, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager@ex.test")
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    import_id = created.json()["id"]
    pdf = (_FIXTURES / fixture).read_bytes()
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": fixture.replace("_", " "), "content_base64": _b64(pdf)},
    )
    assert attached.status_code == 200, attached.text
    assert _drain(db_engine, str(ids["tenant"])) == 1
    return ids, manager, import_id, attached.json()["document"]["sha256"]


def _supplier_items(db_engine: Engine, ids: dict) -> list[tuple[str, uuid.UUID]]:
    with db_engine.connect() as conn:
        return [
            (row.name, row.reference_product_id)
            for row in conn.execute(
                text(
                    "SELECT name, reference_product_id FROM inventory_item "
                    "WHERE tenant_id = :tenant_id AND supplier_id = :supplier_id"
                ),
                {"tenant_id": ids["tenant"], "supplier_id": ids["supplier"]},
            )
        ]


def test_one_receipt_line_becomes_a_supplier_item_of_an_existing_product(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """A line with no supplier item links to the product named inside it and then reaches the order."""
    ids, manager, import_id, _sha = _stored_ivanagro_discount(api_client, db_engine)
    product_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO reference_product (tenant_id, id, code, name, item_class, base_uom, is_active) "
                "VALUES (:tenant_id, :id, 'CPCV', 'Circumvent PCV M', 'supply', 'ea', true)"
            ),
            {"tenant_id": ids["tenant"], "id": product_id},
        )
    preview_path = f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order"
    line = api_client.get(preview_path, headers=manager).json()["lines"][0]
    assert line["description"] == "Circumvent Pcv M Iny Fco X 100 Ml 50 Dos"
    assert line["reason"] == "unmatched"
    assert Decimal(str(line["unit_cost"])) == Decimal("223364.67")

    missing = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/catalog-lines",
        headers=with_fresh_idempotency(manager),
        json={"line_index": 5},
    )
    assert missing.status_code == 409, missing.text

    registered = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/catalog-lines",
        headers=with_fresh_idempotency(manager),
        json={"line_index": 0},
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["products_reused"] == 1
    assert registered.json()["items_created"] == 1
    assert _supplier_items(db_engine, ids) == [("Circumvent Pcv M Iny Fco X 100 Ml 50 Dos", product_id)]
    assert api_client.get(preview_path, headers=manager).json()["lines"][0]["reason"] == "included"

    opened = api_client.post(preview_path, headers=with_fresh_idempotency(manager))
    assert opened.status_code == 200, opened.text
    assert opened.json()["created"] is True


def test_reviewer_corrects_a_line_name_and_the_supplier_item_uses_it(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """The typed name replaces the parsed one in the preview, the item, and the order."""
    ids, manager, import_id, _sha = _stored_ivanagro_discount(api_client, db_engine)
    base = f"/api/v1/procurement/receipt-imports/{import_id}"

    bad = api_client.post(
        f"{base}/catalog-lines",
        headers=with_fresh_idempotency(manager),
        json={"item_name": "Sin linea"},
    )
    assert bad.status_code == 409, bad.text

    registered = api_client.post(
        f"{base}/catalog-lines",
        headers=with_fresh_idempotency(manager),
        json={"line_index": 0, "item_name": "  Circumvent PCV M 100 ml  "},
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["items_created"] == 1
    assert [name for name, _product in _supplier_items(db_engine, ids)] == ["Circumvent PCV M 100 ml"]

    line = api_client.get(f"{base}/purchase-order", headers=manager).json()["lines"][0]
    assert line["description"] == "Circumvent PCV M 100 ml"
    assert line["reason"] == "included"
    opened = api_client.post(f"{base}/purchase-order", headers=with_fresh_idempotency(manager))
    assert opened.status_code == 200, opened.text
    assert opened.json()["created"] is True


def test_a_line_with_no_price_registers_a_supplier_item_without_a_currency(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """A currency without a unit price is rejected, so an unpriced line omits both."""
    import_id, manager, tenant_id = _upload(
        api_client,
        db_engine,
        ["FACTURA No BIO 19997\nCateter Ejemplo LOTE: 01 CANT: 4 VENC: 30/12/2030"],
    )
    assert _drain(db_engine, tenant_id) == 1
    preview = api_client.get(
        f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order",
        headers=manager,
    )
    assert preview.status_code == 200, preview.text
    line = preview.json()["lines"][0]
    assert line["description"] == "Cateter Ejemplo"
    assert line["unit_cost"] is None
    assert line["reason"] == "unmatched"

    registered = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/catalog-lines",
        headers=with_fresh_idempotency(manager),
        json={"line_index": 0},
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["products_created"] == 1
    assert registered.json()["items_created"] == 1
    with db_engine.connect() as conn:
        stored = conn.execute(
            text("SELECT unit_price, currency FROM inventory_item WHERE name = 'Cateter Ejemplo'")
        ).one()
    assert stored.unit_price is None
    assert stored.currency is None


def test_registering_lines_on_a_pending_order_adds_them_to_the_draft(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """Approvers register catalog rows from Orders while the receipt waits for approval."""
    ids, manager, import_id, sha = _stored_ivanagro_discount(api_client, db_engine)
    order_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number) "
                "VALUES (:tenant_id, :id, :supplier_id, :site_id, :po_number)"
            ),
            {
                "tenant_id": ids["tenant"],
                "id": order_id,
                "supplier_id": ids["supplier"],
                "site_id": ids["site"],
                "po_number": sha,
            },
        )
    listed = api_client.get("/api/v1/procurement/receipt-imports", headers=manager)
    assert next(item for item in listed.json()["items"] if item["id"] == import_id)["state"] == "pending_approval"

    registered = api_client.post(
        f"/api/v1/procurement/purchase-orders/{order_id}/catalog-lines",
        headers=with_fresh_idempotency(manager),
        json={},
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["products_created"] == 1
    assert registered.json()["items_created"] == 1
    order = api_client.get(f"/api/v1/procurement/purchase-orders/{order_id}", headers=manager).json()
    assert len(order["lines"]) == 1
    assert Decimal(str(order["lines"][0]["qty_ordered"])) == Decimal("3")
    assert Decimal(str(order["lines"][0]["unit_cost"])) == Decimal("223364.67")


def test_cancel_removes_the_pdf_and_lets_the_same_file_be_stored_again(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """Cancelling deletes the import and its file, so the same PDF can be stored again."""
    slug, _other, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager@ex.test")
    pdf = _b64(pdf_pages([_ONE]))

    def store() -> str:
        created = api_client.post(
            "/api/v1/procurement/receipt-imports",
            headers=with_fresh_idempotency(manager),
            json=_create_body(ids),
        )
        assert created.status_code == 201, created.text
        stored_id = created.json()["id"]
        attached = api_client.put(
            f"/api/v1/procurement/receipt-imports/{stored_id}/document",
            headers=with_fresh_idempotency(manager),
            json={"filename": "invoice.pdf", "content_base64": pdf},
        )
        assert attached.status_code == 200, attached.text
        return stored_id

    import_id = store()
    assert _drain(db_engine, str(ids["tenant"])) == 1
    assert _count(db_engine, "receipt_document_bundle") == 1
    assert _count(db_engine, "receipt_import_line_fragment") >= 1

    cancelled = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/cancel",
        headers=with_fresh_idempotency(manager),
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["state"] == "cancelled"
    assert cancelled.json()["document"] is None
    assert api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager).status_code == 404
    assert _count(db_engine, "receipt_import") == 0
    assert _count(db_engine, "receipt_document_bundle") == 0
    assert _count(db_engine, "receipt_extraction_run") == 0
    assert _count(db_engine, "receipt_import_line_fragment") == 0
    assert _count(db_engine, "purchase_order") == 0
    with db_engine.connect() as conn:
        trace = conn.execute(
            text(
                "SELECT aggregate_id, payload FROM outbox_event "
                "WHERE tenant_id = :tenant_id AND event_type = 'receipt_import.cancelled'"
            ),
            {"tenant_id": ids["tenant"]},
        ).one()
    assert str(trace.aggregate_id) == import_id
    assert trace.payload["cancelled_by_user_id"] == str(ids["manager"])
    assert trace.payload["original_filename"] == "invoice.pdf"

    again_id = store()
    assert again_id != import_id
    assert _drain(db_engine, str(ids["tenant"])) == 1
    reloaded = api_client.get(f"/api/v1/procurement/receipt-imports/{again_id}", headers=manager)
    assert reloaded.status_code == 200, reloaded.text
    assert reloaded.json()["state"] == "needs_review"


def test_pending_receipt_can_be_withdrawn_with_its_unconfirmed_order(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """Cancelling a pending receipt withdraws the draft order and deletes the PDF."""
    slug, _other, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager@ex.test")
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    import_id = created.json()["id"]
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": "invoice.pdf", "content_base64": _b64(pdf_pages([_ONE]))},
    )
    assert attached.status_code == 200, attached.text
    assert _drain(db_engine, str(ids["tenant"])) == 1
    sha256 = attached.json()["document"]["sha256"]
    order_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number) "
                "VALUES (:tenant_id, :id, :supplier_id, :site_id, :po_number)"
            ),
            {
                "tenant_id": ids["tenant"],
                "id": order_id,
                "supplier_id": ids["supplier"],
                "site_id": ids["site"],
                "po_number": sha256,
            },
        )

    listed = api_client.get("/api/v1/procurement/receipt-imports", headers=manager)
    row = next(item for item in listed.json()["items"] if item["id"] == import_id)
    assert row["state"] == "pending_approval"

    withdrawn = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/cancel",
        headers=with_fresh_idempotency(manager),
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert _count(db_engine, "receipt_document_bundle") == 0
    with db_engine.connect() as conn:
        cancelled_at = conn.execute(
            text("SELECT cancelled_at FROM purchase_order WHERE id = :id"),
            {"id": order_id},
        ).scalar_one()
    assert cancelled_at is not None


def test_a_confirmed_order_keeps_its_receipt(api_client: TestClient, db_engine: Engine) -> None:
    """An approved order is not withdrawn by cancelling the receipt."""
    slug, _other, ids = _seed(db_engine)
    manager = _login(api_client, slug, "manager@ex.test")
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    import_id = created.json()["id"]
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": "invoice.pdf", "content_base64": _b64(pdf_pages([_ONE]))},
    )
    sha256 = attached.json()["document"]["sha256"]
    assert _drain(db_engine, str(ids["tenant"])) == 1
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO purchase_order "
                "(tenant_id, id, supplier_id, destination_site_id, po_number, confirmed_at) "
                "VALUES (:tenant_id, :id, :supplier_id, :site_id, :po_number, now())"
            ),
            {
                "tenant_id": ids["tenant"],
                "id": uuid.uuid4(),
                "supplier_id": ids["supplier"],
                "site_id": ids["site"],
                "po_number": sha256,
            },
        )
    refused = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/cancel",
        headers=with_fresh_idempotency(manager),
    )
    assert refused.status_code == 409, refused.text
    assert _count(db_engine, "receipt_document_bundle") == 1


def test_supplier_change_moves_the_unconfirmed_order(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """The receipt and its draft order take the new supplier, and existing lines close."""
    slug, _other, ids = _seed(db_engine)
    other_supplier = uuid.uuid4()
    order_id = uuid.uuid4()
    line_id = uuid.uuid4()
    item_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO supplier (tenant_id, id, code, name, is_active) "
                "VALUES (:tenant_id, :id, 'OTHER', 'Other Supplier', true)"
            ),
            {"tenant_id": ids["tenant"], "id": other_supplier},
        )
        conn.execute(
            text(
                "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom, is_active, supplier_id) "
                "VALUES (:tenant_id, :id, 'WID', 'Widget', 'supply', 'ea', true, :supplier_id)"
            ),
            {"tenant_id": ids["tenant"], "id": item_id, "supplier_id": ids["supplier"]},
        )
    manager = _login(api_client, slug, "manager@ex.test")
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    import_id = created.json()["id"]
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={"filename": "invoice.pdf", "content_base64": _b64(pdf_pages([_ONE]))},
    )
    sha256 = attached.json()["document"]["sha256"]
    assert _drain(db_engine, str(ids["tenant"])) == 1
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number) "
                "VALUES (:tenant_id, :id, :supplier_id, :site_id, :po_number)"
            ),
            {
                "tenant_id": ids["tenant"],
                "id": order_id,
                "supplier_id": ids["supplier"],
                "site_id": ids["site"],
                "po_number": sha256,
            },
        )
        conn.execute(
            text(
                "INSERT INTO purchase_order_line "
                "(tenant_id, id, purchase_order_id, line_number, item_id, qty_ordered, qty_uom, unit_cost, currency) "
                "VALUES (:tenant_id, :id, :order_id, 1, :item_id, 1, 'ea', 10, 'COP')"
            ),
            {"tenant_id": ids["tenant"], "id": line_id, "order_id": order_id, "item_id": item_id},
        )

    changed = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/supplier",
        headers=with_fresh_idempotency(manager),
        json={"supplier_id": str(other_supplier)},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["supplier_id"] == str(other_supplier)
    with db_engine.connect() as conn:
        stored = conn.execute(
            text(
                "SELECT po.supplier_id, pol.cancelled_at IS NOT NULL "
                "FROM purchase_order po JOIN purchase_order_line pol ON pol.purchase_order_id = po.id "
                "WHERE po.id = :id"
            ),
            {"id": order_id},
        ).one()
    assert stored[0] == other_supplier
    assert stored[1] is True


def test_uploader_loads_one_unconfirmed_order_after_review(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """Reading the PDF does not open an order. The uploader's click opens one draft."""
    slug, _other, ids = _seed(db_engine)
    product_id = uuid.uuid4()
    item_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) "
                "VALUES (:tenant_id, :user_id, :role_id, :site_id)"
            ),
            {
                "tenant_id": ids["tenant"],
                "user_id": ids["viewer"],
                "role_id": ids["role"],
                "site_id": ids["site"],
            },
        )
        conn.execute(
            text(
                "INSERT INTO reference_product (tenant_id, id, code, name, item_class, base_uom, is_active) "
                "VALUES (:tenant_id, :id, 'AMOX', 'Amoxicilina', 'supply', 'ea', true)"
            ),
            {"tenant_id": ids["tenant"], "id": product_id},
        )
        conn.execute(
            text(
                "INSERT INTO inventory_item ("
                "tenant_id, id, code, name, item_class, base_uom, is_active, reference_product_id, supplier_id"
                ") VALUES ("
                ":tenant_id, :id, 'AMOX', 'Amoxicilina', 'supply', 'ea', true, :product_id, :supplier_id"
                ")"
            ),
            {
                "tenant_id": ids["tenant"],
                "id": item_id,
                "product_id": product_id,
                "supplier_id": ids["supplier"],
            },
        )
    manager = _login(api_client, slug, "manager@ex.test")
    colleague = _login(api_client, slug, "viewer@ex.test")
    created = api_client.post(
        "/api/v1/procurement/receipt-imports",
        headers=with_fresh_idempotency(manager),
        json=_create_body(ids),
    )
    assert created.status_code == 201, created.text
    assert created.json()["created_by_user_id"] == str(ids["manager"])
    import_id = created.json()["id"]
    attached = api_client.put(
        f"/api/v1/procurement/receipt-imports/{import_id}/document",
        headers=with_fresh_idempotency(manager),
        json={
            "filename": "invoice.pdf",
            "content_base64": _b64(pdf_pages(["FACTURA No BIO 19997\n1 Amoxicilina 2.00 15.00"])),
        },
    )
    assert attached.status_code == 200, attached.text
    assert _drain(db_engine, str(ids["tenant"])) == 1
    loaded = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["state"] == "needs_review"
    assert _count(db_engine, "purchase_order") == 0

    preview = api_client.get(
        f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order",
        headers=manager,
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["created"] is False
    assert preview.json()["purchase_order_id"] is None
    assert any(line["included"] for line in preview.json()["lines"])
    assert _count(db_engine, "purchase_order") == 0

    denied = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order",
        headers=with_fresh_idempotency(colleague),
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["error_code"] == "RECEIPT_ORDER_UPLOADER_ONLY"
    assert _count(db_engine, "purchase_order") == 0

    opened = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order",
        headers=with_fresh_idempotency(manager),
    )
    assert opened.status_code == 200, opened.text
    body = opened.json()
    assert body["created"] is True
    assert body["purchase_order_id"]
    pending = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    assert pending.json()["state"] == "pending_approval"
    listed = api_client.get("/api/v1/procurement/purchase-orders", headers=manager)
    assert listed.status_code == 200, listed.text
    summary = next(item for item in listed.json()["items"] if item["id"] == body["purchase_order_id"])
    assert summary["receipt_filename"] == "invoice.pdf"

    again = api_client.post(
        f"/api/v1/procurement/receipt-imports/{import_id}/purchase-order",
        headers=with_fresh_idempotency(manager),
    )
    assert again.status_code == 200, again.text
    assert again.json()["created"] is False
    assert again.json()["purchase_order_id"] == body["purchase_order_id"]
    assert _count(db_engine, "purchase_order") == 1

    rejected = api_client.post(
        f"/api/v1/procurement/purchase-orders/{body['purchase_order_id']}/cancel",
        headers=with_fresh_idempotency(manager),
        json={},
    )
    assert rejected.status_code == 200, rejected.text
    kept = api_client.get(f"/api/v1/procurement/receipt-imports/{import_id}", headers=manager)
    assert kept.status_code == 200, kept.text
    assert kept.json()["state"] == "cancelled_by_approver"
    assert kept.json()["document"]["original_filename"] == "invoice.pdf"
    with db_engine.connect() as conn:
        confirmed_at = conn.execute(
            text("SELECT confirmed_at FROM purchase_order WHERE id = :id"),
            {"id": body["purchase_order_id"]},
        ).scalar_one()
    assert confirmed_at is None
    assert _count(db_engine, "input_transaction") == 0
    assert _count(db_engine, "purchase_order") == 1
