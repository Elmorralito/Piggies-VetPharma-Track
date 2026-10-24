"""HTTP contract tests for VFD consume, withdrawal, and evidence (FR-8.x / NFR-4.2)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_MEDICAL_PRODUCT
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH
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


def _login(client: TestClient, *, tenant_slug: str, email: str, password: str) -> str:
    return access_token(client, tenant_slug=tenant_slug, email=email, password=password)


def _seed_vfd_world(
    engine: Engine,
    *,
    dose_limit: Decimal = Decimal("50"),
    revoked_at: datetime | None = None,
) -> dict[str, object]:
    hasher = Argon2PasswordHasher()
    password = "correct-horse-battery"
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    item_id = uuid.uuid4()
    group_id = uuid.uuid4()
    vfd_id = uuid.uuid4()
    lot_id = uuid.uuid4()
    slug = f"t-{tenant_id.hex[:8]}"
    email = f"u-{user_id.hex[:8]}@example.com"
    received_at = datetime(2026, 1, 1, tzinfo=UTC)

    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'User', 'User', false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {"tenant_id": tenant_id, "id": role_id, "code": ROLE_DISPATCH, "name": ROLE_DISPATCH},
        )
        conn.execute(
            text(
                "INSERT INTO site (tenant_id, id, code, name, timezone) VALUES (:tenant_id, :id, 'S1', 'Site', 'UTC')"
            ),
            {"tenant_id": tenant_id, "id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO user_role (tenant_id, user_id, role_id, site_id)"
                " VALUES (:tenant_id, :user_id, :role_id, :site_id)"
            ),
            {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "role_id": role_id,
                "site_id": site_id,
            },
        )
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :id, :site_id, 'B1', 'Barn')"
            ),
            {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :id, :barn_id, 'P1', 'Pen')"
            ),
            {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'BIN1', 'Bin')"
            ),
            {"tenant_id": tenant_id, "id": bin_id, "pen_id": pen_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
                VALUES (:tenant_id, :id, 'MED-1', 'Med', :item_class, 'mg')
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO medical_product (
                    tenant_id, id, item_class, requires_vfd, withdrawal_days, storage_condition
                )
                VALUES (:tenant_id, :id, :item_class, true, 7, 'ambient')
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO animal_group (tenant_id, id, site_id, code, name)
                VALUES (:tenant_id, :id, :site_id, 'G1', 'Group')
                """
            ),
            {"tenant_id": tenant_id, "id": group_id, "site_id": site_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO vfd (
                    tenant_id, id, authorization_code, version, item_id, animal_group_id,
                    dose_limit, dose_uom, valid_from, valid_to, revoked_at
                )
                VALUES (
                    :tenant_id, :id, 'VFD-A', 1, :item_id, :group_id,
                    :dose_limit, 'mg', :valid_from, :valid_to, :revoked_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": vfd_id,
                "item_id": item_id,
                "group_id": group_id,
                "dose_limit": dose_limit,
                "valid_from": datetime(2026, 1, 1, tzinfo=UTC),
                "valid_to": datetime(2026, 12, 31, tzinfo=UTC),
                "revoked_at": revoked_at,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, expiry_date, received_at
                )
                VALUES (:tenant_id, :id, :item_id, :bin_id, 'LOT-1', :expiry, :received_at)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "expiry": (datetime(2027, 1, 1, tzinfo=UTC)).date(),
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
                    500, 'mg', :occurred_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_id": lot_id,
                "occurred_at": received_at,
            },
        )

    return {
        "tenant_slug": slug,
        "email": email,
        "password": password,
        "item_id": item_id,
        "bin_id": bin_id,
        "vfd_id": vfd_id,
        "group_id": group_id,
    }


def test_consume_without_vfd_returns_403(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_vfd_world(db_engine)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    response = api_client.post(
        "/api/v1/stock/consume",
        headers=bearer_headers(token),
        json={
            "item_id": str(world["item_id"]),
            "bin_id": str(world["bin_id"]),
            "quantity": "10",
            "quantity_uom": "mg",
            "occurred_at": "2026-06-01T12:00:00Z",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["error_code"] == "VFD_AUTHORIZATION_REQUIRED"


def test_consume_dose_overshoot_returns_422(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_vfd_world(db_engine, dose_limit=Decimal("10"))
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    headers = bearer_headers(token)
    ok = api_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(headers),
        json={
            "item_id": str(world["item_id"]),
            "bin_id": str(world["bin_id"]),
            "quantity": "10",
            "quantity_uom": "mg",
            "occurred_at": "2026-06-01T12:00:00Z",
            "vfd_id": str(world["vfd_id"]),
        },
    )
    assert ok.status_code == 200, ok.text
    excess = api_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(headers),
        json={
            "item_id": str(world["item_id"]),
            "bin_id": str(world["bin_id"]),
            "quantity": "1",
            "quantity_uom": "mg",
            "occurred_at": "2026-06-02T12:00:00Z",
            "vfd_id": str(world["vfd_id"]),
        },
    )
    assert excess.status_code == 422
    body = excess.json()["error"]
    assert body["error_code"] == "DOSE_LIMIT_EXCEEDED"
    assert "already_consumed" in body["details"]


def test_withdrawal_and_evidence_endpoints(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_vfd_world(db_engine)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    headers = bearer_headers(token)
    consume = api_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(headers),
        json={
            "item_id": str(world["item_id"]),
            "bin_id": str(world["bin_id"]),
            "quantity": "5",
            "quantity_uom": "mg",
            "occurred_at": "2026-06-01T12:00:00Z",
            "vfd_id": str(world["vfd_id"]),
        },
    )
    assert consume.status_code == 200, consume.text

    withdrawal = api_client.get(
        f"/api/v1/compliance/animal-groups/{world['group_id']}/withdrawal-clearance",
        headers=with_fresh_idempotency(headers),
        params={"item_id": str(world["item_id"]), "as_of": "2026-06-05T12:00:00Z"},
    )
    assert withdrawal.status_code == 200, withdrawal.text
    assert withdrawal.json()["is_clear_now"] is False
    assert withdrawal.headers.get("cache-control", "").lower() == "no-store"

    missing_group = api_client.get(
        f"/api/v1/compliance/animal-groups/{uuid.uuid4()}/withdrawal-clearance",
        headers=with_fresh_idempotency(headers),
        params={"item_id": str(world["item_id"])},
    )
    assert missing_group.status_code == 404
    assert missing_group.json()["error"]["error_code"] == "ANIMAL_GROUP_NOT_FOUND"

    evidence = api_client.get(
        f"/api/v1/compliance/vfds/{world['vfd_id']}/evidence",
        headers=with_fresh_idempotency(headers),
    )
    assert evidence.status_code == 200, evidence.text
    payload = evidence.json()
    assert payload["net_consumed_dose"] == "5.000000" or Decimal(payload["net_consumed_dose"]) == Decimal("5")
    assert len(payload["legs"]) == 1
    assert payload["legs"][0]["actor_user_id"] is not None


def test_revoked_vfd_returns_403(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_vfd_world(
        db_engine,
        revoked_at=datetime(2026, 5, 1, tzinfo=UTC),
    )
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    response = api_client.post(
        "/api/v1/stock/consume",
        headers=bearer_headers(token),
        json={
            "item_id": str(world["item_id"]),
            "bin_id": str(world["bin_id"]),
            "quantity": "1",
            "quantity_uom": "mg",
            "occurred_at": "2026-06-01T12:00:00Z",
            "vfd_id": str(world["vfd_id"]),
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["error_code"] == "VFD_NOT_APPLICABLE"
