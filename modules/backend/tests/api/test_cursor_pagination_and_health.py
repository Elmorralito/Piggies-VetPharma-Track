"""Cursor pagination contract tests for collection endpoints (FR-9.3)."""

from __future__ import annotations

import uuid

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
from support.http_headers import bearer_headers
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


def _seed_catalog(engine: Engine, *, item_count: int) -> dict[str, object]:
    hasher = Argon2PasswordHasher()
    password = "correct-horse-battery"
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    slug = f"t-{tenant_id.hex[:8]}"
    email = f"u-{user_id.hex[:8]}@example.com"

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
        for index in range(item_count):
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_item
                      (tenant_id, id, code, name, item_class, base_uom, is_active)
                    VALUES
                      (:tenant_id, :id, :code, :name, :item_class, 'kg', true)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": uuid.uuid4(),
                    "code": f"ITEM-{index:04d}",
                    "name": f"Item {index}",
                    "item_class": ITEM_CLASS_SUPPLY,
                },
            )

    return {
        "tenant_id": tenant_id,
        "tenant_slug": slug,
        "email": email,
        "password": password,
    }


def _seed_bin_with_stock_lines(engine: Engine, *, line_count: int) -> dict[str, object]:
    """Auth world + one bin with ``line_count`` positive on-hand item lines."""
    from datetime import UTC, datetime
    from decimal import Decimal

    world = _seed_catalog(engine, item_count=0)
    tenant_id = world["tenant_id"]
    assert isinstance(tenant_id, uuid.UUID)
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    occurred = datetime(2026, 1, 1, tzinfo=UTC)

    with engine.begin() as conn:
        # Reuse the site already created by _seed_catalog — fetch it.
        existing_site = conn.execute(
            text("SELECT id FROM site WHERE tenant_id = :tenant_id LIMIT 1"),
            {"tenant_id": tenant_id},
        ).scalar_one()
        site_id = existing_site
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
        for index in range(line_count):
            item_id = uuid.uuid4()
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_item
                      (tenant_id, id, code, name, item_class, base_uom, is_active)
                    VALUES
                      (:tenant_id, :id, :code, :name, :item_class, 'kg', true)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": item_id,
                    "code": f"BIN-{index:04d}",
                    "name": f"Bin item {index}",
                    "item_class": ITEM_CLASS_SUPPLY,
                },
            )
            conn.execute(
                text(
                    """
                    INSERT INTO input_transaction
                      (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity,
                       quantity_uom, occurred_at)
                    VALUES
                      (:tenant_id, :id, :item_id, :bin_id, NULL, 'adjustment', :qty,
                       'kg', :occurred_at)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": uuid.uuid4(),
                    "item_id": item_id,
                    "bin_id": bin_id,
                    "qty": Decimal("5"),
                    "occurred_at": occurred,
                },
            )

    return {
        **world,
        "bin_id": bin_id,
    }


def test_items_list_empty_page(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_catalog(db_engine, item_count=0)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    response = api_client.get("/api/v1/items", headers=bearer_headers(token))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["items"] == []
    assert body["next_cursor"] is None


def test_items_list_single_and_multi_page(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_catalog(db_engine, item_count=5)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    headers = bearer_headers(token)

    first = api_client.get("/api/v1/items", params={"limit": 2}, headers=headers)
    assert first.status_code == 200, first.text
    page1 = first.json()
    assert len(page1["items"]) == 2
    assert page1["next_cursor"] is not None
    codes1 = [row["code"] for row in page1["items"]]

    second = api_client.get(
        "/api/v1/items",
        params={"limit": 2, "cursor": page1["next_cursor"]},
        headers=headers,
    )
    assert second.status_code == 200, second.text
    page2 = second.json()
    assert len(page2["items"]) == 2
    codes2 = [row["code"] for row in page2["items"]]
    assert set(codes1).isdisjoint(codes2)

    third = api_client.get(
        "/api/v1/items",
        params={"limit": 2, "cursor": page2["next_cursor"]},
        headers=headers,
    )
    assert third.status_code == 200, third.text
    page3 = third.json()
    assert len(page3["items"]) == 1
    assert page3["next_cursor"] is None
    all_codes = codes1 + codes2 + [page3["items"][0]["code"]]
    assert all_codes == sorted(all_codes)


def test_bin_contents_empty_page(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_bin_with_stock_lines(db_engine, line_count=0)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    response = api_client.get(
        f"/api/v1/stock/bins/{world['bin_id']}/contents",
        headers=bearer_headers(token),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["lines"] == []
    assert body["next_cursor"] is None


def test_bin_contents_single_and_multi_page(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_bin_with_stock_lines(db_engine, line_count=5)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    headers = bearer_headers(token)
    path = f"/api/v1/stock/bins/{world['bin_id']}/contents"

    first = api_client.get(path, params={"limit": 2}, headers=headers)
    assert first.status_code == 200, first.text
    page1 = first.json()
    assert len(page1["lines"]) == 2
    assert page1["next_cursor"] is not None
    ids1 = [row["item_id"] for row in page1["lines"]]

    second = api_client.get(path, params={"limit": 2, "cursor": page1["next_cursor"]}, headers=headers)
    assert second.status_code == 200, second.text
    page2 = second.json()
    assert len(page2["lines"]) == 2
    ids2 = [row["item_id"] for row in page2["lines"]]
    assert set(ids1).isdisjoint(ids2)

    third = api_client.get(path, params={"limit": 2, "cursor": page2["next_cursor"]}, headers=headers)
    assert third.status_code == 200, third.text
    page3 = third.json()
    assert len(page3["lines"]) == 1
    assert page3["next_cursor"] is None
    all_ids = ids1 + ids2 + [page3["lines"][0]["item_id"]]
    assert all_ids == sorted(all_ids)


def test_items_list_stable_under_concurrent_inserts(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    """Forward pagination neither skips nor duplicates under mid-scan inserts (FR-9.3)."""
    import threading

    world = _seed_catalog(db_engine, item_count=6)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    headers = bearer_headers(token)
    tenant_id = world["tenant_id"]
    assert isinstance(tenant_id, uuid.UUID)

    first = api_client.get("/api/v1/items", params={"limit": 2}, headers=headers)
    assert first.status_code == 200, first.text
    page1 = first.json()
    assert len(page1["items"]) == 2
    cursor = page1["next_cursor"]
    seen = {row["code"] for row in page1["items"]}

    inserted: list[str] = []
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def _insert_mid_range() -> None:
        try:
            barrier.wait(timeout=10)
            # Codes that sort after ITEM-0001 and before ITEM-0005.
            with db_engine.begin() as conn:
                for suffix in ("0001a", "0001b"):
                    code = f"ITEM-{suffix}"
                    conn.execute(
                        text(
                            """
                            INSERT INTO inventory_item
                              (tenant_id, id, code, name, item_class, base_uom, is_active)
                            VALUES
                              (:tenant_id, :id, :code, :name, :item_class, 'kg', true)
                            """
                        ),
                        {
                            "tenant_id": tenant_id,
                            "id": uuid.uuid4(),
                            "code": code,
                            "name": code,
                            "item_class": ITEM_CLASS_SUPPLY,
                        },
                    )
                    inserted.append(code)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    inserter = threading.Thread(target=_insert_mid_range)
    inserter.start()
    barrier.wait(timeout=10)
    inserter.join(timeout=30)
    assert not errors, errors

    # Drain remaining pages.
    while cursor is not None:
        response = api_client.get(
            "/api/v1/items",
            params={"limit": 2, "cursor": cursor},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        body = response.json()
        for row in body["items"]:
            assert row["code"] not in seen, f"duplicate {row['code']}"
            seen.add(row["code"])
        cursor = body["next_cursor"]

    # Original 6 plus 2 concurrent inserts, no gaps among the original set.
    assert {"ITEM-0000", "ITEM-0001", "ITEM-0002", "ITEM-0003", "ITEM-0004", "ITEM-0005"} <= seen
    assert set(inserted) <= seen
    assert len(seen) == 8


def test_health_endpoints(api_client: TestClient, db_engine: Engine) -> None:
    live = api_client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = api_client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["checks"]["postgres"] == "ok"
    assert ready.json()["checks"]["redis"] == "not_required"

    summary = api_client.get("/health")
    assert summary.status_code == 200
    body = summary.json()
    assert body["status"] == "ok"
    assert "sli" not in body  # metrics require auth

    seeded = _seed_catalog(db_engine, item_count=1)
    token = _login(
        api_client,
        tenant_slug=str(seeded["tenant_slug"]),
        email=str(seeded["email"]),
        password=str(seeded["password"]),
    )
    authed = api_client.get("/health", headers={"Authorization": f"Bearer {token}"})
    assert authed.status_code == 200
    assert "sli" in authed.json()
