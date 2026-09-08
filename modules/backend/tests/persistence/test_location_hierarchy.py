"""FR-1.3 — site → barn → pen → bin hierarchy against real PostgreSQL."""

from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    PrimaryKeyConstraint,
    UniqueConstraint,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

LOCATION_TABLES = frozenset({"site", "barn", "pen", "bin"})
ALL_TENANT_OWNED = frozenset({"tenant", "app_user", "role", "user_role", *LOCATION_TABLES})


def _insert_tenant(engine: Engine, *, name: str, slug: str) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": name, "slug": slug},
        )
    return tenant_id


def _insert_site(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    name: str = "Site",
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


def _insert_barn(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
    code: str,
    name: str = "Barn",
) -> uuid.UUID:
    barn_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO barn (tenant_id, id, site_id, code, name)
                VALUES (:tenant_id, :id, :site_id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": barn_id,
                "site_id": site_id,
                "code": code,
                "name": name,
            },
        )
    return barn_id


def _insert_pen(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    barn_id: uuid.UUID,
    code: str,
    name: str = "Pen",
) -> uuid.UUID:
    pen_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO pen (tenant_id, id, barn_id, code, name)
                VALUES (:tenant_id, :id, :barn_id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": pen_id,
                "barn_id": barn_id,
                "code": code,
                "name": name,
            },
        )
    return pen_id


def _insert_bin(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    pen_id: uuid.UUID,
    code: str,
    name: str = "Bin",
    capacity_quantity: Decimal | None = None,
    capacity_uom: str | None = None,
) -> uuid.UUID:
    bin_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO bin (
                    tenant_id, id, pen_id, code, name, capacity_quantity, capacity_uom
                )
                VALUES (
                    :tenant_id, :id, :pen_id, :code, :name,
                    :capacity_quantity, :capacity_uom
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": bin_id,
                "pen_id": pen_id,
                "code": code,
                "name": name,
                "capacity_quantity": capacity_quantity,
                "capacity_uom": capacity_uom,
            },
        )
    return bin_id


def _full_chain(engine: Engine, *, tenant_id: uuid.UUID, prefix: str = "A") -> uuid.UUID:
    site_id = _insert_site(engine, tenant_id=tenant_id, code=f"{prefix}-SITE")
    barn_id = _insert_barn(engine, tenant_id=tenant_id, site_id=site_id, code=f"{prefix}-BARN")
    pen_id = _insert_pen(engine, tenant_id=tenant_id, barn_id=barn_id, code=f"{prefix}-PEN")
    return _insert_bin(
        engine,
        tenant_id=tenant_id,
        pen_id=pen_id,
        code=f"{prefix}-BIN",
        capacity_quantity=Decimal("1000.5"),
        capacity_uom="kg",
    )


@pytest.mark.parametrize("table_name", sorted(LOCATION_TABLES))
def test_location_tables_require_non_null_tenant_id(db_engine: Engine, table_name: str) -> None:
    columns = {col["name"]: col for col in inspect(db_engine).get_columns(table_name)}
    assert "tenant_id" in columns
    assert columns["tenant_id"]["nullable"] is False


def test_full_hierarchy_insert_succeeds(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    bin_id = _full_chain(db_engine, tenant_id=tenant_id)
    with db_engine.begin() as conn:
        row = conn.execute(
            text("SELECT code, capacity_quantity, capacity_uom FROM bin WHERE id = :id"),
            {"id": bin_id},
        ).one()
    assert row.code == "A-BIN"
    assert row.capacity_quantity == Decimal("1000.500000")
    assert row.capacity_uom == "kg"


def test_site_code_uniqueness_is_scoped_by_tenant(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    code = "NORTH"

    _insert_site(db_engine, tenant_id=tenant_a, code=code)
    _insert_site(db_engine, tenant_id=tenant_b, code=code)

    with pytest.raises(IntegrityError):
        _insert_site(db_engine, tenant_id=tenant_a, code=code)


def test_barn_code_uniqueness_is_scoped_by_site(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    site_a = _insert_site(db_engine, tenant_id=tenant_id, code="SITE-A")
    site_b = _insert_site(db_engine, tenant_id=tenant_id, code="SITE-B")
    code = "B1"

    _insert_barn(db_engine, tenant_id=tenant_id, site_id=site_a, code=code)
    _insert_barn(db_engine, tenant_id=tenant_id, site_id=site_b, code=code)

    with pytest.raises(IntegrityError):
        _insert_barn(db_engine, tenant_id=tenant_id, site_id=site_a, code=code)


def test_cross_tenant_barn_parent_fk_is_rejected(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    site_b = _insert_site(db_engine, tenant_id=tenant_b, code="SITE-B")

    with pytest.raises(IntegrityError):
        _insert_barn(db_engine, tenant_id=tenant_a, site_id=site_b, code="B1")


def test_cross_tenant_pen_parent_fk_is_rejected(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    site_b = _insert_site(db_engine, tenant_id=tenant_b, code="SITE-B")
    barn_b = _insert_barn(db_engine, tenant_id=tenant_b, site_id=site_b, code="B1")

    with pytest.raises(IntegrityError):
        _insert_pen(db_engine, tenant_id=tenant_a, barn_id=barn_b, code="P1")


def test_cross_tenant_bin_parent_fk_is_rejected(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    site_b = _insert_site(db_engine, tenant_id=tenant_b, code="SITE-B")
    barn_b = _insert_barn(db_engine, tenant_id=tenant_b, site_id=site_b, code="B1")
    pen_b = _insert_pen(db_engine, tenant_id=tenant_b, barn_id=barn_b, code="P1")

    with pytest.raises(IntegrityError):
        _insert_bin(db_engine, tenant_id=tenant_a, pen_id=pen_b, code="BIN1")


def test_bin_capacity_requires_matching_uom(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    site_id = _insert_site(db_engine, tenant_id=tenant_id, code="S1")
    barn_id = _insert_barn(db_engine, tenant_id=tenant_id, site_id=site_id, code="B1")
    pen_id = _insert_pen(db_engine, tenant_id=tenant_id, barn_id=barn_id, code="P1")

    with pytest.raises(IntegrityError):
        _insert_bin(
            db_engine,
            tenant_id=tenant_id,
            pen_id=pen_id,
            code="BIN-QTY-ONLY",
            capacity_quantity=Decimal("10"),
            capacity_uom=None,
        )

    with pytest.raises(IntegrityError):
        _insert_bin(
            db_engine,
            tenant_id=tenant_id,
            pen_id=pen_id,
            code="BIN-UOM-ONLY",
            capacity_quantity=None,
            capacity_uom="kg",
        )


def test_bin_capacity_rejects_non_positive_quantity(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    site_id = _insert_site(db_engine, tenant_id=tenant_id, code="S1")
    barn_id = _insert_barn(db_engine, tenant_id=tenant_id, site_id=site_id, code="B1")
    pen_id = _insert_pen(db_engine, tenant_id=tenant_id, barn_id=barn_id, code="P1")

    with pytest.raises(IntegrityError):
        _insert_bin(
            db_engine,
            tenant_id=tenant_id,
            pen_id=pen_id,
            code="BIN-ZERO",
            capacity_quantity=Decimal("0"),
            capacity_uom="kg",
        )


def test_bin_without_capacity_is_allowed(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    site_id = _insert_site(db_engine, tenant_id=tenant_id, code="S1")
    barn_id = _insert_barn(db_engine, tenant_id=tenant_id, site_id=site_id, code="B1")
    pen_id = _insert_pen(db_engine, tenant_id=tenant_id, barn_id=barn_id, code="P1")
    _insert_bin(db_engine, tenant_id=tenant_id, pen_id=pen_id, code="BIN-OPEN")


@pytest.mark.parametrize("table_name", sorted(LOCATION_TABLES))
def test_null_tenant_id_insert_is_rejected(db_engine: Engine, table_name: str) -> None:
    statements = {
        "site": (
            """
            INSERT INTO site (tenant_id, id, code, name)
            VALUES (NULL, :id, :code, :name)
            """,
            {"id": uuid.uuid4(), "code": "broken", "name": "Broken"},
        ),
        "barn": (
            """
            INSERT INTO barn (tenant_id, id, site_id, code, name)
            VALUES (NULL, :id, :site_id, :code, :name)
            """,
            {
                "id": uuid.uuid4(),
                "site_id": uuid.uuid4(),
                "code": "broken",
                "name": "Broken",
            },
        ),
        "pen": (
            """
            INSERT INTO pen (tenant_id, id, barn_id, code, name)
            VALUES (NULL, :id, :barn_id, :code, :name)
            """,
            {
                "id": uuid.uuid4(),
                "barn_id": uuid.uuid4(),
                "code": "broken",
                "name": "Broken",
            },
        ),
        "bin": (
            """
            INSERT INTO bin (tenant_id, id, pen_id, code, name)
            VALUES (NULL, :id, :pen_id, :code, :name)
            """,
            {
                "id": uuid.uuid4(),
                "pen_id": uuid.uuid4(),
                "code": "broken",
                "name": "Broken",
            },
        ),
    }
    sql, params = statements[table_name]
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(text(sql), params)


def test_hierarchy_query_indexes_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    expected = {
        "barn": "ix_barn_tenant_id_site_id",
        "pen": "ix_pen_tenant_id_barn_id",
        "bin": "ix_bin_tenant_id_pen_id",
    }
    for table_name, index_name in expected.items():
        names = {ix["name"] for ix in inspector.get_indexes(table_name)}
        assert index_name in names


def test_orm_constraint_names_match_migrated_database(db_engine: Engine) -> None:
    """Guard ORM↔Alembic constraint-name drift for FR-1.3 tables."""
    inspector = inspect(db_engine)
    assert LOCATION_TABLES.issubset(set(inspector.get_table_names()))

    for table in Base.metadata.sorted_tables:
        if table.name not in LOCATION_TABLES:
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

        db_checks = {ck["name"] for ck in inspector.get_check_constraints(table.name) if ck["name"]}
        for constraint in table.constraints:
            if isinstance(constraint, CheckConstraint) and constraint.name is not None:
                assert constraint.name in db_checks

        db_indexes = {ix["name"]: ix for ix in inspector.get_indexes(table.name)}
        for index in table.indexes:
            assert index.name in db_indexes
            assert db_indexes[index.name]["unique"] is index.unique


def test_alembic_downgrade_and_upgrade_preserves_location_tables() -> None:
    """Prove FR-1.3 revision upgrades and downgrades cleanly."""
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            assert LOCATION_TABLES.issubset(set(inspect(engine).get_table_names()))

            command.downgrade(cfg, "0002_fr12_user_password_hash")
            names_after_fr12 = set(inspect(engine).get_table_names())
            assert LOCATION_TABLES.isdisjoint(names_after_fr12)
            assert {"tenant", "app_user", "role", "user_role"}.issubset(names_after_fr12)

            command.upgrade(cfg, "head")
            assert ALL_TENANT_OWNED.issubset(set(inspect(engine).get_table_names()))
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
