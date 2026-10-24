"""FR-1.1 — tenant ownership constraints against real PostgreSQL."""

from __future__ import annotations

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import ForeignKeyConstraint, PrimaryKeyConstraint, UniqueConstraint, create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

EXPECTED_TABLES = frozenset({"tenant", "app_user", "role", "user_role", "external_identity"})


def _insert_tenant(engine: Engine, *, name: str, slug: str) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": name, "slug": slug},
        )
    return tenant_id


def _insert_user(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    email: str,
    display_name: str = "User",
    password_hash: str = "!",
) -> uuid.UUID:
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
                "display_name": display_name,
                "password_hash": password_hash,
            },
        )
    return user_id


def _insert_role(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    name: str = "Role",
) -> uuid.UUID:
    role_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO role (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {"tenant_id": tenant_id, "id": role_id, "code": code, "name": name},
        )
    return role_id


def _insert_site(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str = "SITE-A",
    name: str = "Site A",
) -> uuid.UUID:
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {"tenant_id": tenant_id, "id": site_id, "code": code, "name": name},
        )
    return site_id


def test_tenant_owned_tables_require_non_null_tenant_id(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    for table_name in ("app_user", "role", "user_role"):
        columns = {col["name"]: col for col in inspector.get_columns(table_name)}
        assert "tenant_id" in columns
        assert columns["tenant_id"]["nullable"] is False


def test_email_uniqueness_is_scoped_by_tenant(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    email = "shared@example.com"

    _insert_user(db_engine, tenant_id=tenant_a, email=email)
    _insert_user(db_engine, tenant_id=tenant_b, email=email)

    with pytest.raises(IntegrityError):
        _insert_user(db_engine, tenant_id=tenant_a, email=email)


def test_email_uniqueness_is_case_insensitive_within_tenant(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    _insert_user(db_engine, tenant_id=tenant_id, email="Admin@Example.com")

    with pytest.raises(IntegrityError):
        _insert_user(db_engine, tenant_id=tenant_id, email="admin@example.com")


def test_role_code_uniqueness_is_scoped_by_tenant(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    code = "approver"

    _insert_role(db_engine, tenant_id=tenant_a, code=code)
    _insert_role(db_engine, tenant_id=tenant_b, code=code)

    with pytest.raises(IntegrityError):
        _insert_role(db_engine, tenant_id=tenant_a, code=code)


def test_cross_tenant_user_role_fk_is_rejected(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    user_a = _insert_user(db_engine, tenant_id=tenant_a, email="a@example.com")
    role_b = _insert_role(db_engine, tenant_id=tenant_b, code="approver")
    site_a = _insert_site(db_engine, tenant_id=tenant_a, code="SITE-A")

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        # Same tenant_id as the user, but role_id belongs to another tenant.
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
                "role_id": role_b,
                "site_id": site_a,
            },
        )


def test_user_role_rejects_mismatched_user_tenant(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    user_a = _insert_user(db_engine, tenant_id=tenant_a, email="a@example.com")
    role_b = _insert_role(db_engine, tenant_id=tenant_b, code="barn_staff")
    site_b = _insert_site(db_engine, tenant_id=tenant_b, code="SITE-B")

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        # tenant_id matches the role, but user_id belongs to another tenant.
        conn.execute(
            text(
                """
                INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                VALUES (:tenant_id, :user_id, :role_id, :site_id)
                """
            ),
            {
                "tenant_id": tenant_b,
                "user_id": user_a,
                "role_id": role_b,
                "site_id": site_b,
            },
        )


@pytest.mark.parametrize("table_name", ["app_user", "role", "user_role"])
def test_null_tenant_id_insert_is_rejected(db_engine: Engine, table_name: str) -> None:
    statements = {
        "app_user": (
            """
            INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
            VALUES (NULL, :id, :email, :display_name, :display_name, false, :password_hash)
            """,
            {
                "id": uuid.uuid4(),
                "email": "null-tenant@example.com",
                "display_name": "Broken",
                "password_hash": "!",
            },
        ),
        "role": (
            """
            INSERT INTO role (tenant_id, id, code, name)
            VALUES (NULL, :id, :code, :name)
            """,
            {"id": uuid.uuid4(), "code": "broken", "name": "Broken"},
        ),
        "user_role": (
            """
            INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
            VALUES (NULL, :user_id, :role_id, :site_id)
            """,
            {
                "user_id": uuid.uuid4(),
                "role_id": uuid.uuid4(),
                "site_id": uuid.uuid4(),
            },
        ),
    }
    sql, params = statements[table_name]
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(text(sql), params)


def test_same_tenant_user_role_succeeds(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    user_id = _insert_user(db_engine, tenant_id=tenant_id, email="a@example.com")
    role_id = _insert_role(db_engine, tenant_id=tenant_id, code="barn_staff")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)

    with db_engine.begin() as conn:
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


def test_orm_constraint_names_match_migrated_database(db_engine: Engine) -> None:
    """Guard ORM↔Alembic constraint-name drift for FR-1.1 tables."""
    inspector = inspect(db_engine)
    assert EXPECTED_TABLES.issubset(set(inspector.get_table_names()))

    for table in Base.metadata.sorted_tables:
        if table.name not in EXPECTED_TABLES:
            continue

        db_pk = inspector.get_pk_constraint(table.name)
        orm_pk = next(c for c in table.constraints if isinstance(c, PrimaryKeyConstraint))
        assert db_pk["name"] == orm_pk.name
        assert list(db_pk["constrained_columns"]) == [col.name for col in orm_pk.columns]

        db_fks = {fk["name"]: fk for fk in inspector.get_foreign_keys(table.name)}
        for fk in table.foreign_key_constraints:
            assert isinstance(fk, ForeignKeyConstraint)
            assert fk.name in db_fks
            assert list(db_fks[fk.name]["constrained_columns"]) == list(fk.column_keys)

        db_uniques = {uq["name"]: uq for uq in inspector.get_unique_constraints(table.name) if uq["name"] is not None}
        for constraint in table.constraints:
            if isinstance(constraint, UniqueConstraint):
                assert constraint.name in db_uniques
                assert list(db_uniques[constraint.name]["column_names"]) == [col.name for col in constraint.columns]

        db_indexes = {ix["name"]: ix for ix in inspector.get_indexes(table.name)}
        for index in table.indexes:
            assert index.name in db_indexes
            assert db_indexes[index.name]["unique"] is index.unique


def test_alembic_downgrade_and_upgrade() -> None:
    """Prove the FR-1.1 revision is reversible on an isolated database."""
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            command.downgrade(cfg, "base")
            assert "tenant" not in inspect(engine).get_table_names()

            command.upgrade(cfg, "head")
            names = set(inspect(engine).get_table_names())
            assert EXPECTED_TABLES.issubset(names)
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
