"""FR-1.4 — site-scoped user_role constraints against real PostgreSQL."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError


def _insert_tenant(engine: Engine, *, name: str, slug: str) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": name, "slug": slug},
        )
    return tenant_id


def _insert_user(engine: Engine, *, tenant_id: uuid.UUID, email: str) -> uuid.UUID:
    user_id = uuid.uuid4()
    with engine.begin() as conn:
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
                "display_name": "User",
                "password_hash": "!",
            },
        )
    return user_id


def _insert_role(engine: Engine, *, tenant_id: uuid.UUID, code: str) -> uuid.UUID:
    role_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO role (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {"tenant_id": tenant_id, "id": role_id, "code": code, "name": code},
        )
    return role_id


def _insert_site(engine: Engine, *, tenant_id: uuid.UUID, code: str) -> uuid.UUID:
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {"tenant_id": tenant_id, "id": site_id, "code": code, "name": code},
        )
    return site_id


def test_user_role_requires_non_null_site_id(db_engine: Engine) -> None:
    columns = {col["name"]: col for col in inspect(db_engine).get_columns("user_role")}
    assert "site_id" in columns
    assert columns["site_id"]["nullable"] is False


def test_user_role_rejects_cross_tenant_site(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    user_a = _insert_user(db_engine, tenant_id=tenant_a, email="a@example.com")
    role_a = _insert_role(db_engine, tenant_id=tenant_a, code="approver")
    site_b = _insert_site(db_engine, tenant_id=tenant_b, code="SITE-B")

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                VALUES (:tenant_id, :user_id, :role_id, :site_id)
                """
            ),
            {
                "tenant_id": tenant_a,
                "user_id": user_a,
                "role_id": role_a,
                "site_id": site_b,
            },
        )


def test_same_role_may_be_granted_at_multiple_sites(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    user_id = _insert_user(db_engine, tenant_id=tenant_id, email="a@example.com")
    role_id = _insert_role(db_engine, tenant_id=tenant_id, code="approver")
    site_a = _insert_site(db_engine, tenant_id=tenant_id, code="SITE-A")
    site_b = _insert_site(db_engine, tenant_id=tenant_id, code="SITE-B")

    with db_engine.begin() as conn:
        for site_id in (site_a, site_b):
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
