"""HTTP tests for inventory-count conflicts and zero-variance adjust (FR-6.2 / FR-6.3)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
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


def _seed_tenant_user(
    engine: Engine,
    *,
    tenant_slug: str,
    email: str,
    password: str,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    dispatch_role_id = uuid.uuid4()
    approver_role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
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
                "display_name": "Barn lead",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {
                "tenant_id": tenant_id,
                "id": dispatch_role_id,
                "code": ROLE_DISPATCH,
                "name": ROLE_DISPATCH,
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {
                "tenant_id": tenant_id,
                "id": approver_role_id,
                "code": ROLE_APPROVER,
                "name": ROLE_APPROVER,
            },
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'S1', 'Site')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        for role_id in (dispatch_role_id, approver_role_id):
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
    return tenant_id, user_id, site_id


def _seed_bin_item_stock(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
    quantity: Decimal,
) -> tuple[uuid.UUID, uuid.UUID]:
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    item_id = uuid.uuid4()
    lot_id = uuid.uuid4()
    txn_id = uuid.uuid4()
    received_at = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :id, :site_id, 'BC', 'Barn')"
            ),
            {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :id, :barn_id, 'PC', 'Pen')"
            ),
            {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'BIN', 'Bin')"),
            {"tenant_id": tenant_id, "id": bin_id, "pen_id": pen_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (
                    :tenant_id, :id, 'ITEM-C', 'Item C', :item_class, 'ea'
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
                    :tenant_id, :id, :item_id, :bin_id, 'LOT-C',
                    :expiry_date, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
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
                "bin_id": bin_id,
                "lot_id": lot_id,
                "quantity": quantity,
                "occurred_at": received_at,
            },
        )
    return bin_id, item_id


def _login(client: TestClient, *, tenant_slug: str, email: str, password: str) -> str:
    return access_token(client, tenant_slug=tenant_slug, email=email, password=password)


def _open_count_with_line(
    client: TestClient,
    *,
    headers: dict[str, str],
    bin_id: uuid.UUID,
    item_id: uuid.UUID,
    counted_qty: str,
) -> tuple[str, str]:
    opened = client.post(
        "/api/v1/counts",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "opened_at": "2026-09-11T10:00:00Z",
        },
    )
    assert opened.status_code == 201
    count_id = opened.json()["count_id"]

    lined = client.put(
        f"/api/v1/counts/{count_id}/lines",
        headers=with_fresh_idempotency(headers),
        json={
            "item_id": str(item_id),
            "counted_qty": counted_qty,
            "quantity_uom": "ea",
        },
    )
    assert lined.status_code == 200
    line_id = lined.json()["lines"][0]["line_id"]
    return count_id, line_id


def test_second_close_and_line_edit_return_409(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-http-409"
    email = "counter@example.com"
    password = "s3cret-password"
    tenant_id, _user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    count_id, _line_id = _open_count_with_line(
        api_client,
        headers=with_fresh_idempotency(headers),
        bin_id=bin_id,
        item_id=item_id,
        counted_qty="8",
    )

    closed = api_client.post(
        f"/api/v1/counts/{count_id}/close",
        headers=with_fresh_idempotency(headers),
        json={"closed_at": "2026-09-11T11:00:00Z"},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    assert closed.json()["lines"][0]["expected_qty"] == "10.000000"
    assert closed.json()["lines"][0]["variance"] == "-2.000000"

    second_close = api_client.post(
        f"/api/v1/counts/{count_id}/close",
        headers=with_fresh_idempotency(headers),
        json={"closed_at": "2026-09-11T12:00:00Z"},
    )
    assert second_close.status_code == 409
    assert second_close.json()["error"]["error_code"] == "COUNT_STATE_CONFLICT"

    edit = api_client.put(
        f"/api/v1/counts/{count_id}/lines",
        headers=with_fresh_idempotency(headers),
        json={
            "item_id": str(item_id),
            "counted_qty": "7",
            "quantity_uom": "ea",
        },
    )
    assert edit.status_code == 409
    assert edit.json()["error"]["error_code"] == "COUNT_STATE_CONFLICT"


def test_zero_variance_adjustment_returns_422(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-http-422"
    email = "counter2@example.com"
    password = "s3cret-password"
    tenant_id, user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    count_id, line_id = _open_count_with_line(
        api_client,
        headers=with_fresh_idempotency(headers),
        bin_id=bin_id,
        item_id=item_id,
        counted_qty="10",
    )

    closed = api_client.post(
        f"/api/v1/counts/{count_id}/close",
        headers=with_fresh_idempotency(headers),
        json={"closed_at": "2026-09-11T11:00:00Z"},
    )
    assert closed.status_code == 200
    assert closed.json()["lines"][0]["variance"] == "0.000000"

    with db_engine.connect() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()

    adjusted = api_client.post(
        f"/api/v1/counts/{count_id}/lines/{line_id}/adjust",
        headers=with_fresh_idempotency(headers),
        json={
            "reason_code": "NOOP",
            "approved_by_user_id": str(user_id),
            "occurred_at": "2026-09-11T12:00:00Z",
        },
    )
    assert adjusted.status_code == 422
    assert adjusted.json()["error"]["error_code"] == "ZERO_VARIANCE_ADJUSTMENT"

    with db_engine.connect() as conn:
        after = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()
    assert after == before


def test_complete_count_auto_adjusts_non_zero_variance(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-complete-adj"
    email = "completer@example.com"
    password = "s3cret-password"
    tenant_id, _user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    with db_engine.connect() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()

    completed = api_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "item_id": str(item_id),
            "counted_qty": "8",
            "quantity_uom": "ea",
            "occurred_at": "2026-09-11T11:00:00Z",
        },
    )
    assert completed.status_code == 201, completed.text
    body = completed.json()
    assert body["adjusted"] is True
    assert body["adjustment_transaction_id"] is not None
    assert body["count"]["status"] == "closed"
    assert body["count"]["lines"][0]["variance"] == "-2.000000"
    assert body["count"]["lines"][0]["adjustment_transaction_id"] is not None

    with db_engine.connect() as conn:
        after = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()
        on_hand = conn.execute(
            text(
                """
                SELECT coalesce(sum(quantity), 0)
                FROM input_transaction
                WHERE tenant_id = :tenant_id AND item_id = :item_id AND bin_id = :bin_id
                """
            ),
            {"tenant_id": tenant_id, "item_id": item_id, "bin_id": bin_id},
        ).scalar_one()
    assert after == before + 1
    assert Decimal(str(on_hand)) == Decimal("8")


def test_complete_count_skips_adjust_when_zero_variance(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-complete-zero"
    email = "completer2@example.com"
    password = "s3cret-password"
    tenant_id, _user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    with db_engine.connect() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()

    completed = api_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "item_id": str(item_id),
            "counted_qty": "10",
            "quantity_uom": "ea",
        },
    )
    assert completed.status_code == 201, completed.text
    body = completed.json()
    assert body["adjusted"] is False
    assert body["adjustment_transaction_id"] is None
    assert body["count"]["status"] == "closed"
    assert body["count"]["lines"][0]["variance"] == "0.000000"

    with db_engine.connect() as conn:
        after = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()
    assert after == before


def test_complete_count_allows_manager_without_approver_role(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """Self-approval: inventory_manager alone can complete with variance."""
    tenant_slug = "count-mgr-only"
    email = "mgr-only@example.com"
    password = "s3cret-password"
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    dispatch_role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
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
                "display_name": "Manager only",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {
                "tenant_id": tenant_id,
                "id": dispatch_role_id,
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
                "role_id": dispatch_role_id,
                "site_id": site_id,
            },
        )

    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("5"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    completed = api_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "item_id": str(item_id),
            "counted_qty": "4",
            "quantity_uom": "ea",
        },
    )
    assert completed.status_code == 201, completed.text
    assert completed.json()["adjusted"] is True


def test_complete_skips_adjust_within_tolerance(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-tol"
    email = "tol@example.com"
    password = "s3cret-password"
    tenant_id, _user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE tenant SET count_variance_tolerance = 2 WHERE id = :tenant_id"),
            {"tenant_id": tenant_id},
        )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    with db_engine.connect() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()

    completed = api_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "item_id": str(item_id),
            "counted_qty": "9",
            "quantity_uom": "ea",
        },
    )
    assert completed.status_code == 201, completed.text
    body = completed.json()
    assert body["adjusted"] is False
    assert body["within_tolerance"] is True
    assert body["needs_approver"] is False

    with db_engine.connect() as conn:
        after = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()
    assert after == before

    listed = api_client.get("/api/v1/counts/exceptions", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["items"] == []


def test_complete_needs_approver_above_threshold(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-thr"
    email = "thr@example.com"
    password = "s3cret-password"
    tenant_id, user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE tenant SET count_approver_threshold = 1 WHERE id = :tenant_id"),
            {"tenant_id": tenant_id},
        )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    completed = api_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "item_id": str(item_id),
            "counted_qty": "7",
            "quantity_uom": "ea",
        },
    )
    assert completed.status_code == 201, completed.text
    body = completed.json()
    assert body["adjusted"] is False
    assert body["needs_approver"] is True

    count_id = body["count"]["count_id"]
    line_id = body["count"]["lines"][0]["line_id"]

    blocked = api_client.post(
        f"/api/v1/counts/{count_id}/lines/{line_id}/adjust",
        headers=with_fresh_idempotency(headers),
        json={
            "reason_code": "PHYSICAL_COUNT",
            "approved_by_user_id": str(user_id),
        },
    )
    assert blocked.status_code == 422
    assert blocked.json()["error"]["error_code"] == "COUNT_DISTINCT_APPROVER_REQUIRED"


def test_exceptions_list_unadjusted_variances(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-exc"
    email = "exc@example.com"
    password = "s3cret-password"
    tenant_id, _user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    count_id, line_id = _open_count_with_line(
        api_client,
        headers=with_fresh_idempotency(headers),
        bin_id=bin_id,
        item_id=item_id,
        counted_qty="7",
    )
    closed = api_client.post(
        f"/api/v1/counts/{count_id}/close",
        headers=with_fresh_idempotency(headers),
        json={"closed_at": "2026-09-11T11:00:00Z"},
    )
    assert closed.status_code == 200

    listed = api_client.get("/api/v1/counts/exceptions", headers=headers)
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["count_id"] == str(count_id)
    assert items[0]["line_id"] == str(line_id)
    assert items[0]["variance"] == "-3.000000"
    assert items[0]["bin_id"] == str(bin_id)


def test_due_bins_respect_stale_window(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-due"
    email = "due@example.com"
    password = "s3cret-password"
    tenant_id, _user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    counted_at = datetime.now(tz=UTC) - timedelta(days=30)
    completed = api_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "item_id": str(item_id),
            "counted_qty": "10",
            "quantity_uom": "ea",
            "occurred_at": counted_at.isoformat().replace("+00:00", "Z"),
        },
    )
    assert completed.status_code == 201, completed.text

    stale = api_client.get(
        "/api/v1/counts/due",
        headers=headers,
        params={"stale_days": 7},
    )
    assert stale.status_code == 200, stale.text
    assert any(row["bin_id"] == str(bin_id) for row in stale.json()["items"])

    fresh = api_client.get(
        "/api/v1/counts/due",
        headers=headers,
        params={"stale_days": 60},
    )
    assert fresh.status_code == 200
    assert not any(row["bin_id"] == str(bin_id) for row in fresh.json()["items"])


def test_complete_count_multi_line_adjusts_each_variance(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-complete-multi"
    email = "multi@example.com"
    password = "s3cret-password"
    tenant_id, _user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, item_a = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    item_b = uuid.uuid4()
    lot_b = uuid.uuid4()
    txn_b = uuid.uuid4()
    received_at = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (
                    :tenant_id, :id, 'ITEM-D', 'Item D', :item_class, 'ea'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_b,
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
                    :tenant_id, :id, :item_id, :bin_id, 'LOT-D',
                    :expiry_date, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_b,
                "item_id": item_b,
                "bin_id": bin_id,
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
                "id": txn_b,
                "item_id": item_b,
                "bin_id": bin_id,
                "lot_id": lot_b,
                "quantity": Decimal("5"),
                "occurred_at": received_at,
            },
        )

    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    with db_engine.connect() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()

    completed = api_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(headers),
        json={
            "bin_id": str(bin_id),
            "lines": [
                {
                    "item_id": str(item_a),
                    "counted_qty": "8",
                    "quantity_uom": "ea",
                },
                {
                    "item_id": str(item_b),
                    "counted_qty": "5",
                    "quantity_uom": "ea",
                },
            ],
            "occurred_at": "2026-09-11T11:00:00Z",
        },
    )
    assert completed.status_code == 201, completed.text
    body = completed.json()
    assert body["count"]["status"] == "closed"
    assert len(body["count"]["lines"]) == 2
    by_item = {line["item_id"]: line for line in body["count"]["lines"]}
    assert by_item[str(item_a)]["variance"] == "-2.000000"
    assert by_item[str(item_a)]["adjustment_transaction_id"] is not None
    assert by_item[str(item_b)]["variance"] == "0.000000"
    assert by_item[str(item_b)]["adjustment_transaction_id"] is None
    assert body["adjusted"] is True

    with db_engine.connect() as conn:
        after = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant_id},
        ).scalar_one()
    assert after == before + 1


def test_list_count_approvers_for_bin(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_slug = "count-approvers"
    email = "approver-list@example.com"
    password = "s3cret-password"
    tenant_id, user_id, site_id = _seed_tenant_user(
        db_engine,
        tenant_slug=tenant_slug,
        email=email,
        password=password,
    )
    bin_id, _item_id = _seed_bin_item_stock(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        quantity=Decimal("10"),
    )
    token = _login(api_client, tenant_slug=tenant_slug, email=email, password=password)
    headers = bearer_headers(token)

    listed = api_client.get(
        "/api/v1/counts/approvers",
        headers=headers,
        params={"bin_id": str(bin_id)},
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["user_id"] == str(user_id)
    assert items[0]["email"] == email
    assert items[0]["display_name"] == "Barn lead"
