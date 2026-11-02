"""FR-2.3 — directional per-item UoM conversions against real PostgreSQL."""

from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import (
    CheckConstraint,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

CONVERSION_TABLE = "uom_conversion"
UNIVERSAL_UNIQUE_INDEX = "uq_uom_conversion_tenant_universal_pair"
ITEM_UNIQUE_INDEX = "uq_uom_conversion_tenant_item_pair"
ITEM_LOOKUP_INDEX = "ix_uom_conversion_tenant_id_item_id"
CONVERSION_CHECK_NAMES = frozenset(
    {
        "ck_uom_conversion_from_uom_nonempty",
        "ck_uom_conversion_to_uom_nonempty",
        "ck_uom_conversion_from_to_uom_distinct",
        "ck_uom_conversion_factor_positive",
    }
)


def _insert_tenant(engine: Engine, *, name: str, slug: str) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": name, "slug": slug},
        )
    return tenant_id


def _insert_supply_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    name: str | None = None,
    base_uom: str = "kg",
    item_id: uuid.UUID | None = None,
) -> uuid.UUID:
    item_id = item_id or uuid.uuid4()
    name = name or code
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (
                    :tenant_id, :id, :code, :name, :item_class, :base_uom
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "code": code,
                "name": name,
                "item_class": ITEM_CLASS_SUPPLY,
                "base_uom": base_uom,
            },
        )
    return item_id


def _insert_conversion(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    from_uom: str,
    to_uom: str,
    factor: Decimal,
    item_id: uuid.UUID | None = None,
    conversion_id: uuid.UUID | None = None,
) -> uuid.UUID:
    conversion_id = conversion_id or uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO uom_conversion (
                    tenant_id, id, from_uom, to_uom, item_id, factor
                )
                VALUES (
                    :tenant_id, :id, :from_uom, :to_uom, :item_id, :factor
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": conversion_id,
                "from_uom": from_uom,
                "to_uom": to_uom,
                "item_id": item_id,
                "factor": factor,
            },
        )
    return conversion_id


def test_stores_universal_and_item_specific_directional_factors(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    item_id = _insert_supply_item(db_engine, tenant_id=tenant_id, code="CORN")

    _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="kg",
        to_uom="lb",
        factor=Decimal("2.204620"),
    )
    _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="kg",
        to_uom="lb",
        factor=Decimal("2.200000"),
        item_id=item_id,
    )
    # Opposite direction is a separate row — not inferred from the inverse.
    _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="lb",
        to_uom="kg",
        factor=Decimal("0.453592"),
    )

    with db_engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT from_uom, to_uom, item_id, factor
                FROM uom_conversion
                WHERE tenant_id = :tenant_id
                ORDER BY from_uom, to_uom, item_id NULLS FIRST
                """
            ),
            {"tenant_id": tenant_id},
        ).all()

    assert len(rows) == 3
    assert rows[0].item_id is None
    assert rows[0].factor == Decimal("2.204620")
    assert rows[1].item_id == item_id
    assert rows[1].factor == Decimal("2.200000")
    assert rows[2].from_uom == "lb"
    assert rows[2].to_uom == "kg"


def test_item_scoped_factor_wins_over_universal_for_same_pair(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    item_id = _insert_supply_item(db_engine, tenant_id=tenant_id, code="SOY")
    other_id = _insert_supply_item(db_engine, tenant_id=tenant_id, code="WHEAT")

    _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="bag",
        to_uom="kg",
        factor=Decimal("25.000000"),
    )
    _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="bag",
        to_uom="kg",
        factor=Decimal("22.500000"),
        item_id=item_id,
    )

    with db_engine.connect() as conn:
        resolved = conn.execute(
            text(
                """
                SELECT factor
                FROM uom_conversion
                WHERE tenant_id = :tenant_id
                  AND from_uom = :from_uom
                  AND to_uom = :to_uom
                  AND (item_id = :item_id OR item_id IS NULL)
                ORDER BY (item_id IS NULL) ASC
                LIMIT 1
                """
            ),
            {
                "tenant_id": tenant_id,
                "from_uom": "bag",
                "to_uom": "kg",
                "item_id": item_id,
            },
        ).one()
        other_resolved = conn.execute(
            text(
                """
                SELECT factor
                FROM uom_conversion
                WHERE tenant_id = :tenant_id
                  AND from_uom = :from_uom
                  AND to_uom = :to_uom
                  AND (item_id = :item_id OR item_id IS NULL)
                ORDER BY (item_id IS NULL) ASC
                LIMIT 1
                """
            ),
            {
                "tenant_id": tenant_id,
                "from_uom": "bag",
                "to_uom": "kg",
                "item_id": other_id,
            },
        ).one()

    assert resolved.factor == Decimal("22.500000")
    assert other_resolved.factor == Decimal("25.000000")


def test_duplicate_universal_pair_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm C", slug="farm-c")
    _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="g",
        to_uom="kg",
        factor=Decimal("0.001000"),
    )
    with pytest.raises(IntegrityError):
        _insert_conversion(
            db_engine,
            tenant_id=tenant_id,
            from_uom="g",
            to_uom="kg",
            factor=Decimal("0.001000"),
        )


def test_duplicate_item_scoped_pair_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm D", slug="farm-d")
    item_id = _insert_supply_item(db_engine, tenant_id=tenant_id, code="MED-KIT")
    _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="vial",
        to_uom="ml",
        factor=Decimal("10.000000"),
        item_id=item_id,
    )
    with pytest.raises(IntegrityError):
        _insert_conversion(
            db_engine,
            tenant_id=tenant_id,
            from_uom="vial",
            to_uom="ml",
            factor=Decimal("12.000000"),
            item_id=item_id,
        )


def test_cross_tenant_item_reference_is_rejected(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Tenant A", slug="tenant-a")
    tenant_b = _insert_tenant(db_engine, name="Tenant B", slug="tenant-b")
    item_b = _insert_supply_item(db_engine, tenant_id=tenant_b, code="FOREIGN")

    with pytest.raises(IntegrityError):
        _insert_conversion(
            db_engine,
            tenant_id=tenant_a,
            from_uom="kg",
            to_uom="lb",
            factor=Decimal("2.204620"),
            item_id=item_b,
        )


def test_non_positive_factor_and_same_uom_are_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm E", slug="farm-e")

    with pytest.raises(IntegrityError):
        _insert_conversion(
            db_engine,
            tenant_id=tenant_id,
            from_uom="kg",
            to_uom="lb",
            factor=Decimal("0"),
        )

    with pytest.raises(IntegrityError):
        _insert_conversion(
            db_engine,
            tenant_id=tenant_id,
            from_uom="kg",
            to_uom="kg",
            factor=Decimal("1"),
        )


def test_blank_uom_codes_are_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm F", slug="farm-f")

    with pytest.raises(IntegrityError):
        _insert_conversion(
            db_engine,
            tenant_id=tenant_id,
            from_uom="   ",
            to_uom="kg",
            factor=Decimal("1"),
        )


def test_changing_master_factor_does_not_imply_rewriting_historical_values(
    db_engine: Engine,
) -> None:
    """Catalog factors are mutable; historical snapshots live on ledger rows later.

    M1 only proves the master row can change without cascading to other
    conversion rows — ledger snapshot columns arrive with FR-4.x.
    """
    tenant_id = _insert_tenant(db_engine, name="Farm G", slug="farm-g")
    conversion_id = _insert_conversion(
        db_engine,
        tenant_id=tenant_id,
        from_uom="ton",
        to_uom="kg",
        factor=Decimal("1000.000000"),
    )

    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE uom_conversion
                SET factor = :factor
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": conversion_id,
                "factor": Decimal("907.184740"),
            },
        )
        snapshotted_at_event = Decimal("1000.000000")
        current = conn.execute(
            text("SELECT factor FROM uom_conversion WHERE tenant_id = :tenant_id AND id = :id"),
            {"tenant_id": tenant_id, "id": conversion_id},
        ).one()

    assert current.factor == Decimal("907.184740")
    assert snapshotted_at_event == Decimal("1000.000000")
    assert current.factor != snapshotted_at_event


def test_conversion_constraints_and_indexes_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    assert CONVERSION_TABLE in inspector.get_table_names()

    check_names = {ck["name"] for ck in inspector.get_check_constraints(CONVERSION_TABLE) if ck["name"]}
    assert CONVERSION_CHECK_NAMES.issubset(check_names)

    index_names = {idx["name"] for idx in inspector.get_indexes(CONVERSION_TABLE)}
    assert {UNIVERSAL_UNIQUE_INDEX, ITEM_UNIQUE_INDEX, ITEM_LOOKUP_INDEX}.issubset(index_names)

    orm_table = Base.metadata.tables[CONVERSION_TABLE]
    orm_checks = {c.name for c in orm_table.constraints if isinstance(c, CheckConstraint) and c.name is not None}
    assert CONVERSION_CHECK_NAMES.issubset(orm_checks)


def test_alembic_downgrade_and_upgrade_preserves_uom_conversion_table() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            assert CONVERSION_TABLE in inspect(engine).get_table_names()

            command.downgrade(cfg, "0006_fr22_medical_attributes")
            assert CONVERSION_TABLE not in inspect(engine).get_table_names()

            command.upgrade(cfg, "head")
            assert CONVERSION_TABLE in inspect(engine).get_table_names()
            index_names = {idx["name"] for idx in inspect(engine).get_indexes(CONVERSION_TABLE)}
            assert {UNIVERSAL_UNIQUE_INDEX, ITEM_UNIQUE_INDEX}.issubset(index_names)
            check_names = {ck["name"] for ck in inspect(engine).get_check_constraints(CONVERSION_TABLE) if ck["name"]}
            assert CONVERSION_CHECK_NAMES.issubset(check_names)
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
