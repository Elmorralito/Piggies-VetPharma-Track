"""HTTP tests for stock-transfer state conflicts (FR-5.2 / FR-5.3)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import bearer_headers, with_fresh_idempotency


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


def _seed_tenant_user(
    engine: Engine,
    *,
    tenant_slug: str,
    email: str,
    password: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": tenant_slug, "slug": tenant_slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (tenant_id, id, email, display_name, password_hash)
                VALUES (:tenant_id, :id, :email, :display_name, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "display_name": "Barn lead",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {
                "tenant_id": tenant_id,
                "id": role_id,
                "code": ROLE_DISPATCH,
                "name": ROLE_DISPATCH,
            },
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'S1', 'Site')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                VALUES (:tenant_id, :user_id, :role_id, :site_id)
                """
            ),
            {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "role_id": role_id,
                "site_id": site_id,
            },
        )
    return tenant_id, user_id


def _seed_bins_item_lot(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    quantity: Decimal,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    source_bin_id = uuid.uuid4()
    dest_bin_id = uuid.uuid4()
    item_id = uuid.uuid4()
    lot_id = uuid.uuid4()
    txn_id = uuid.uuid4()
    received_at = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'SX', 'Site X')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :id, :site_id, 'BX', 'Barn')"
            ),
            {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :id, :barn_id, 'PX', 'Pen')"
            ),
            {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'SRC', 'Source')"
            ),
            {"tenant_id": tenant_id, "id": source_bin_id, "pen_id": pen_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'DST', 'Dest')"
            ),
            {"tenant_id": tenant_id, "id": dest_bin_id, "pen_id": pen_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (
                    :tenant_id, :id, 'ITEM-T', 'Item T', :item_class, 'ea'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_SUPPLY,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code,
                    expiry_date, received_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, 'LOT-T',
                    :expiry_date, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": source_bin_id,
                "expiry_date": date(2027, 1, 1),
                "received_at": received_at,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO input_transaction (
                    tenant_id, id, item_id, bin_id, lot_id, movement_type,
                    quantity, quantity_uom, occurred_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_id, 'transfer_in',
                    :quantity, 'ea', :occurred_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": txn_id,
                "item_id": item_id,
                "bin_id": source_bin_id,
                "lot_id": lot_id,
                "quantity": quantity,
                "occurred_at": received_at,
            },
        )
    return source_bin_id, dest_bin_id, item_id, lot_id


def _login(client: TestClient, *, tenant_slug: str, email: str, password: str) -> str:
    response = client.post(
        "/v1/auth/token",
        json={"tenant_slug": tenant_slug, "email": email, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_cancel_completed_transfer_returns_409(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "xfer-http"
    email = "lead@example.com"
    password = "s3cret-password"
    tenant_id, _user_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    qty = Decimal("8.000000")
    source_bin_id, dest_bin_id, item_id, lot_id = _seed_bins_item_lot(
        db_engine,
        tenant_id=tenant_id,
        quantity=qty,
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    initiated = api_client.post(
        "/v1/transfers",
        headers=with_fresh_idempotency(headers),
        json={
            "item_id": str(item_id),
            "lot_id": str(lot_id),
            "source_bin_id": str(source_bin_id),
            "destination_bin_id": str(dest_bin_id),
            "quantity": str(qty),
            "quantity_uom": "ea",
            "initiated_at": "2026-09-11T10:00:00Z",
        },
    )
    assert initiated.status_code == 201
    transfer_id = initiated.json()["transfer_id"]

    completed = api_client.post(
        f"/v1/transfers/{transfer_id}/complete",
        headers=with_fresh_idempotency(headers),
        json={"completed_at": "2026-09-11T11:00:00Z"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    # Idempotent complete replay (same transfer id).
    replay = api_client.post(
        f"/v1/transfers/{transfer_id}/complete",
        headers=with_fresh_idempotency(headers),
        json={"completed_at": "2026-09-11T12:00:00Z"},
    )
    assert replay.status_code == 200
    assert replay.json()["outbound_transaction_id"] == completed.json()["outbound_transaction_id"]

    cancelled = api_client.post(
        f"/v1/transfers/{transfer_id}/cancel",
        headers=with_fresh_idempotency(headers),
        json={"cancelled_at": "2026-09-11T13:00:00Z"},
    )
    assert cancelled.status_code == 409
    body = cancelled.json()["error"]
    assert body["error_code"] == "TRANSFER_STATE_CONFLICT"


def test_complete_cancelled_transfer_returns_409(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "xfer-http-2"
    email = "lead2@example.com"
    password = "s3cret-password"
    tenant_id, _user_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    qty = Decimal("3.000000")
    source_bin_id, dest_bin_id, item_id, lot_id = _seed_bins_item_lot(
        db_engine,
        tenant_id=tenant_id,
        quantity=qty,
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    initiated = api_client.post(
        "/v1/transfers",
        headers=with_fresh_idempotency(headers),
        json={
            "item_id": str(item_id),
            "lot_id": str(lot_id),
            "source_bin_id": str(source_bin_id),
            "destination_bin_id": str(dest_bin_id),
            "quantity": str(qty),
            "quantity_uom": "ea",
            "initiated_at": "2026-09-11T10:00:00Z",
        },
    )
    assert initiated.status_code == 201
    transfer_id = initiated.json()["transfer_id"]

    cancelled = api_client.post(
        f"/v1/transfers/{transfer_id}/cancel",
        headers=with_fresh_idempotency(headers),
        json={"cancelled_at": "2026-09-11T10:30:00Z"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Idempotent cancel replay.
    replay = api_client.post(
        f"/v1/transfers/{transfer_id}/cancel",
        headers=with_fresh_idempotency(headers),
        json={"cancelled_at": "2026-09-11T10:45:00Z"},
    )
    assert replay.status_code == 200
    assert replay.json()["cancelled_at"] == cancelled.json()["cancelled_at"]

    completed = api_client.post(
        f"/v1/transfers/{transfer_id}/complete",
        headers=with_fresh_idempotency(headers),
        json={"completed_at": "2026-09-11T11:00:00Z"},
    )
    assert completed.status_code == 409
    assert completed.json()["error"]["error_code"] == "TRANSFER_STATE_CONFLICT"
