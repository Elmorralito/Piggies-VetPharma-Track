"""Confirming a purchase order receives it at the site when the separate receiving step is off."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from api.test_purchase_order_attachments_api import _create_po, _login, _seed
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import with_fresh_idempotency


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


def _seed_bin(engine: Engine, ids: dict[str, uuid.UUID]) -> uuid.UUID:
    barn, pen, bin_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    params = {"tenant_id": ids["tenant"], "site_id": ids["site"], "barn": barn, "pen": pen, "bin": bin_id}
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name, is_active) "
                "VALUES (:tenant_id, :barn, :site_id, 'B1', 'Barn', true)"
            ),
            params,
        )
        conn.execute(
            text(
                "INSERT INTO pen (tenant_id, id, barn_id, code, name, is_active) "
                "VALUES (:tenant_id, :pen, :barn, 'P1', 'Pen', true)"
            ),
            params,
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name, is_active) "
                "VALUES (:tenant_id, :bin, :pen, '_DEFAULT', 'Default', true)"
            ),
            params,
        )
    return bin_id


def _set_receiving(engine: Engine, ids: dict[str, uuid.UUID], enabled: bool) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE tenant SET procurement_receive_enabled = :enabled WHERE id = :tenant_id"),
            {"enabled": enabled, "tenant_id": ids["tenant"]},
        )


def _confirm(client: TestClient, headers: dict[str, str], po_id: str) -> dict[str, object]:
    response = client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/confirm",
        headers=with_fresh_idempotency(headers),
        json={},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_confirm_receives_every_line_when_receiving_is_off(api_client: TestClient, db_engine: Engine) -> None:
    slug, ids = _seed(db_engine)
    bin_id = _seed_bin(db_engine, ids)
    _set_receiving(db_engine, ids, False)
    headers = _login(api_client, slug, "manager")
    po_id = _create_po(api_client, headers, ids)

    body = _confirm(api_client, headers, po_id)

    assert body["status"] != "confirmed"
    assert [Decimal(line["qty_received"]) for line in body["lines"]] == [Decimal(10)]
    with db_engine.connect() as conn:
        lot = conn.execute(
            text("SELECT bin_id, lot_code, expiry_date FROM inventory_lot WHERE tenant_id = :t"),
            {"t": ids["tenant"]},
        ).one()
        movements = conn.execute(
            text(
                "SELECT quantity, unit_cost FROM input_transaction WHERE tenant_id = :t AND movement_type = 'receipt'"
            ),
            {"t": ids["tenant"]},
        ).all()
    assert lot.bin_id == bin_id
    assert lot.lot_code == "PO-ATT-1-L1"
    assert lot.expiry_date is None
    assert [(row.quantity, row.unit_cost) for row in movements] == [(Decimal(10), Decimal("1.5"))]


def test_confirm_only_confirms_when_receiving_is_on(api_client: TestClient, db_engine: Engine) -> None:
    slug, ids = _seed(db_engine)
    _seed_bin(db_engine, ids)
    headers = _login(api_client, slug, "manager")
    po_id = _create_po(api_client, headers, ids)

    body = _confirm(api_client, headers, po_id)

    assert [Decimal(line["qty_received"]) for line in body["lines"]] == [Decimal(0)]
    with db_engine.connect() as conn:
        count = conn.execute(
            text("SELECT count(*) FROM inventory_lot WHERE tenant_id = :t"),
            {"t": ids["tenant"]},
        ).scalar_one()
    assert count == 0


def test_confirm_fails_without_a_bin_and_leaves_the_order_unconfirmed(
    api_client: TestClient, db_engine: Engine
) -> None:
    slug, ids = _seed(db_engine)
    _set_receiving(db_engine, ids, False)
    headers = _login(api_client, slug, "manager")
    po_id = _create_po(api_client, headers, ids)

    response = api_client.post(
        f"/api/v1/procurement/purchase-orders/{po_id}/confirm",
        headers=with_fresh_idempotency(headers),
        json={},
    )

    assert response.status_code >= 400
    detail = api_client.get(f"/api/v1/procurement/purchase-orders/{po_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["confirmed_at"] is None
