"""HTTP tests for replenishment STALE_VERSION and unapproved dispatch (FR-7.2 / FR-7.3)."""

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
from piggies_vetpharma_track.domain.identity.roles import ROLE_APPROVER, ROLE_DISPATCH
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


def _seed_users_and_stock(
    engine: Engine,
) -> tuple[str, str, str, uuid.UUID, uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    dispatcher_id = uuid.uuid4()
    approver_role_id = uuid.uuid4()
    dispatch_role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    item_id = uuid.uuid4()
    lot_id = uuid.uuid4()
    password = "CorrectHorseBatteryStaple1!"
    slug = f"rep-{tenant_id.hex[:8]}"
    received_at = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )
        for user_id, email in (
            (approver_id, "approver@ex.test"),
            (dispatcher_id, "dispatcher@ex.test"),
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
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :code)"),
            {"t": tenant_id, "id": approver_role_id, "code": ROLE_APPROVER},
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :code)"),
            {"t": tenant_id, "id": dispatch_role_id, "code": ROLE_DISPATCH},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S1', 'Site')"),
            {"t": tenant_id, "id": site_id},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": approver_id, "r": approver_role_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": dispatcher_id, "r": dispatch_role_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :site_id, 'B1', 'Barn')"),
            {"t": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :barn_id, 'P1', 'Pen')"),
            {"t": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :pen_id, 'BIN1', 'Bin')"),
            {"t": tenant_id, "id": bin_id, "pen_id": pen_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
                VALUES (:t, :id, 'ITEM', 'Item', :cls, 'ea')
                """
            ),
            {"t": tenant_id, "id": item_id, "cls": ITEM_CLASS_SUPPLY},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, expiry_date, received_at
                )
                VALUES (:t, :id, :item_id, :bin_id, 'LOT1', :expiry, :received_at)
                """
            ),
            {
                "t": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "expiry": date(2027, 1, 1),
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
                    :t, :id, :item_id, :bin_id, :lot_id, 'transfer_in',
                    1, 'ea', :occurred_at
                )
                """
            ),
            {
                "t": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_id": lot_id,
                "occurred_at": received_at,
            },
        )
    return slug, password, "approver@ex.test", bin_id, item_id, dispatcher_id


def _login(client: TestClient, *, slug: str, email: str, password: str) -> str:
    return access_token(client, tenant_slug=slug, email=email, password=password)


def test_stale_version_approve_returns_409(api_client: TestClient, db_engine: Engine) -> None:
    slug, password, approver_email, bin_id, item_id, dispatcher_id = _seed_users_and_stock(db_engine)
    with db_engine.connect() as conn:
        manager_email = conn.execute(
            text("SELECT email FROM app_user WHERE id = :id"),
            {"id": dispatcher_id},
        ).scalar_one()
    manager_headers = bearer_headers(_login(api_client, slug=slug, email=manager_email, password=password))
    headers = bearer_headers(_login(api_client, slug=slug, email=approver_email, password=password))

    policy = api_client.put(
        "/api/v1/replenishment/policies",
        headers=with_fresh_idempotency(manager_headers),
        json={
            "item_id": str(item_id),
            "bin_id": str(bin_id),
            "average_daily_demand": "10",
            "lead_time_days": "1",
            "safety_stock": "0",
            "quantity_uom": "ea",
        },
    )
    assert policy.status_code == 200, policy.text
    assert Decimal(policy.json()["reorder_point"]) == Decimal("10")

    evaluate = api_client.post(
        "/api/v1/replenishment/evaluate",
        headers=with_fresh_idempotency(manager_headers),
        json={},
    )
    assert evaluate.status_code == 200, evaluate.text
    request_id = evaluate.json()["drafts_created"][0]["request_id"]

    stale = api_client.post(
        f"/api/v1/replenishment/requests/{request_id}/approve",
        headers=with_fresh_idempotency(headers),
        json={
            "expected_version": 99,
            "decided_at": "2026-09-11T15:00:00Z",
        },
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["error_code"] == "STALE_VERSION"

    first = api_client.post(
        f"/api/v1/replenishment/requests/{request_id}/approve",
        headers=with_fresh_idempotency(headers),
        json={
            "expected_version": 1,
            "decided_at": "2026-09-11T15:01:00Z",
        },
    )
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "approved"
    assert first.json()["version"] == 2


def test_dispatch_draft_returns_403(api_client: TestClient, db_engine: Engine) -> None:
    slug, password, _approver_email, bin_id, item_id, dispatcher_id = _seed_users_and_stock(db_engine)
    # Use dispatcher credentials for evaluate + dispatch attempt.
    with db_engine.connect() as conn:
        email = conn.execute(
            text("SELECT email FROM app_user WHERE id = :id"),
            {"id": dispatcher_id},
        ).scalar_one()
    token = _login(api_client, slug=slug, email=email, password=password)
    headers = bearer_headers(token)

    assert (
        api_client.put(
            "/api/v1/replenishment/policies",
            headers=with_fresh_idempotency(headers),
            json={
                "item_id": str(item_id),
                "bin_id": str(bin_id),
                "average_daily_demand": "10",
                "lead_time_days": "1",
                "safety_stock": "0",
                "quantity_uom": "ea",
            },
        ).status_code
        == 200
    )
    evaluate = api_client.post("/api/v1/replenishment/evaluate", headers=with_fresh_idempotency(headers), json={})
    assert evaluate.status_code == 200, evaluate.text
    request_id = evaluate.json()["drafts_created"][0]["request_id"]

    denied = api_client.post(
        f"/api/v1/replenishment/requests/{request_id}/dispatch",
        headers=with_fresh_idempotency(headers),
        json={"dispatched_at": "2026-09-11T16:00:00Z"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["error_code"] == "DISPATCH_NOT_APPROVED"
    with db_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM purchase_order")).scalar_one() == 0
