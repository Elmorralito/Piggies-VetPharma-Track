"""Reference-product tags: create, patch, list q/tag filters."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers
from support.password_session import access_token


@pytest.fixture
def auth_settings() -> Settings:
    return isolated_auth_settings()


@pytest.fixture
def auth_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed_admin(engine: Engine, *, tenant_slug: str, email: str, password: str) -> None:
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
                "display_name": "Admin",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {
                "tenant_id": tenant_id,
                "id": role_id,
                "code": ROLE_TENANT_ADMIN,
                "name": ROLE_TENANT_ADMIN,
            },
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {"tenant_id": tenant_id, "id": site_id, "code": "HQ", "name": "HQ"},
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


def test_product_tags_create_patch_and_filters(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    _seed_admin(
        db_engine,
        tenant_slug="tags-tenant",
        email="admin@tags.test",
        password="s3cret-password",
    )
    token = access_token(
        auth_client,
        tenant_slug="tags-tenant",
        email="admin@tags.test",
        password="s3cret-password",
    )
    headers = bearer_headers(token)

    created = auth_client.post(
        "/api/v1/products",
        headers=bearer_headers(token, idempotency_key="create-tagged"),
        json={
            "name": "ANHISTAN INY",
            "item_class": "supply",
            "base_uom": "ml",
            "tags": ["  AntiBiotic ", "injectable", "antibiotic"],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["tags"] == ["antibiotic", "injectable"]
    product_id = body["id"]

    other = auth_client.post(
        "/api/v1/products",
        headers=bearer_headers(token, idempotency_key="create-untagged"),
        json={
            "name": "PLAIN SUPPLY",
            "item_class": "supply",
            "base_uom": "ml",
        },
    )
    assert other.status_code == 201, other.text

    by_q = auth_client.get("/api/v1/products", headers=headers, params={"q": "antibiotic"})
    assert by_q.status_code == 200
    names = {item["name"] for item in by_q.json()["items"]}
    assert "ANHISTAN INY" in names
    assert "PLAIN SUPPLY" not in names

    by_tag = auth_client.get("/api/v1/products", headers=headers, params={"tag": "Injectable"})
    assert by_tag.status_code == 200
    assert [item["name"] for item in by_tag.json()["items"]] == ["ANHISTAN INY"]

    # Tenant-distinct tag listing (+ q substring filter + tenant isolation)
    tenant_tags = auth_client.get("/api/v1/products/tags", headers=headers)
    assert tenant_tags.status_code == 200
    assert tenant_tags.json()["tags"] == ["antibiotic", "injectable"]

    filtered_tags = auth_client.get("/api/v1/products/tags", headers=headers, params={"q": "anti"})
    assert filtered_tags.status_code == 200
    assert filtered_tags.json()["tags"] == ["antibiotic"]

    _seed_admin(
        db_engine,
        tenant_slug="tags-other-tenant",
        email="other@tags.test",
        password="s3cret-password",
    )
    other_token = access_token(
        auth_client,
        tenant_slug="tags-other-tenant",
        email="other@tags.test",
        password="s3cret-password",
    )
    other_tags = auth_client.get("/api/v1/products/tags", headers=bearer_headers(other_token))
    assert other_tags.status_code == 200
    assert other_tags.json()["tags"] == []

    # Supplier items inherit parent product tags and filter via GET /v1/items?tag=...
    untagged_id = other.json()["id"]
    item_tagged = auth_client.post(
        "/api/v1/items",
        headers=bearer_headers(token, idempotency_key="create-item-tagged"),
        json={"reference_product_id": product_id, "name": "ANHISTAN SKU"},
    )
    assert item_tagged.status_code == 201, item_tagged.text
    assert item_tagged.json()["tags"] == ["antibiotic", "injectable"]

    item_untagged = auth_client.post(
        "/api/v1/items",
        headers=bearer_headers(token, idempotency_key="create-item-untagged"),
        json={"reference_product_id": untagged_id, "name": "PLAIN SKU"},
    )
    assert item_untagged.status_code == 201, item_untagged.text
    assert item_untagged.json()["tags"] == []

    items_by_tag = auth_client.get("/api/v1/items", headers=headers, params={"tag": "Injectable"})
    assert items_by_tag.status_code == 200
    assert [row["name"] for row in items_by_tag.json()["items"]] == ["ANHISTAN SKU"]
    assert items_by_tag.json()["items"][0]["tags"] == ["antibiotic", "injectable"]

    items_by_q = auth_client.get("/api/v1/items", headers=headers, params={"q": "antibiotic"})
    assert items_by_q.status_code == 200
    assert [row["name"] for row in items_by_q.json()["items"]] == ["ANHISTAN SKU"]

    detail_item = auth_client.get(f"/api/v1/items/{item_tagged.json()['id']}", headers=headers)
    assert detail_item.status_code == 200
    assert detail_item.json()["tags"] == ["antibiotic", "injectable"]

    patched = auth_client.patch(
        f"/api/v1/products/{product_id}",
        headers=bearer_headers(token, idempotency_key="clear-tags"),
        json={"tags": []},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["tags"] == []

    after_clear = auth_client.get("/api/v1/products", headers=headers, params={"tag": "antibiotic"})
    assert after_clear.status_code == 200
    assert after_clear.json()["items"] == []

    items_after_clear = auth_client.get("/api/v1/items", headers=headers, params={"tag": "antibiotic"})
    assert items_after_clear.status_code == 200
    assert items_after_clear.json()["items"] == []

    tags_after_clear = auth_client.get("/api/v1/products/tags", headers=headers)
    assert tags_after_clear.status_code == 200
    assert tags_after_clear.json()["tags"] == []
