"""FR-2.5 — feed rations and versioned ingredient lines against real PostgreSQL."""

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

from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_SUPPLY,
)
from piggies_vetpharma_track.domain.feed_mill import APPROVED_INCLUSION_TOTAL
from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

RATION_TABLE = "ration"
RATION_LINE_TABLE = "ration_line"
IMMUTABLE_RATION_TRIGGER = "trg_ration_immutable"
IMMUTABLE_LINE_TRIGGER = "trg_ration_line_immutable"
INCLUSION_RATION_TRIGGER = "trg_ration_inclusion_total"
INCLUSION_LINE_TRIGGER = "trg_ration_line_inclusion_total"
RATION_CHECK_NAMES = frozenset(
    {
        "ck_ration_name_nonempty",
        "ck_ration_target_stage_nonempty",
        "ck_ration_version_positive",
    }
)
LINE_CHECK_NAMES = frozenset(
    {
        "ck_ration_line_pct_inclusion_positive",
        "ck_ration_line_pct_inclusion_at_most_approved_total",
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


def _insert_feed_item(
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
                "item_class": ITEM_CLASS_FEED_INGREDIENT,
                "base_uom": base_uom,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO feed_ingredient (tenant_id, id, item_class)
                VALUES (:tenant_id, :id, :item_class)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_FEED_INGREDIENT,
            },
        )
    return item_id


def _insert_supply_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
) -> uuid.UUID:
    item_id = uuid.uuid4()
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
                "name": code,
                "item_class": ITEM_CLASS_SUPPLY,
                "base_uom": "kg",
            },
        )
    return item_id


def _insert_ration_with_lines(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    name: str,
    target_stage: str,
    version: int,
    lines: list[tuple[uuid.UUID, Decimal]],
    ration_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Insert ration + lines in one transaction so deferred inclusion check passes."""
    ration_id = ration_id or uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO ration (tenant_id, id, name, target_stage, version)
                VALUES (:tenant_id, :id, :name, :target_stage, :version)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": ration_id,
                "name": name,
                "target_stage": target_stage,
                "version": version,
            },
        )
        for item_id, pct in lines:
            conn.execute(
                text(
                    """
                    INSERT INTO ration_line (
                        tenant_id, id, ration_id, item_id, pct_inclusion
                    )
                    VALUES (
                        :tenant_id, :id, :ration_id, :item_id, :pct_inclusion
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": uuid.uuid4(),
                    "ration_id": ration_id,
                    "item_id": item_id,
                    "pct_inclusion": pct,
                },
            )
    return ration_id


@pytest.fixture(scope="module")
def db_engine() -> Engine:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            yield engine
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()


def test_stores_immutable_version_with_inclusion_percentages(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Mill Co", slug="mill-co")
    corn = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN")
    soy = _insert_feed_item(db_engine, tenant_id=tenant_id, code="SOY")

    ration_id = _insert_ration_with_lines(
        db_engine,
        tenant_id=tenant_id,
        name="Grower",
        target_stage="grow-finish",
        version=1,
        lines=[(corn, Decimal("60.0000")), (soy, Decimal("40.0000"))],
    )

    with db_engine.connect() as conn:
        ration = conn.execute(
            text("SELECT name, target_stage, version FROM ration WHERE tenant_id = :t AND id = :id"),
            {"t": tenant_id, "id": ration_id},
        ).one()
        total = conn.execute(
            text(
                """
                SELECT SUM(pct_inclusion) AS total
                FROM ration_line
                WHERE tenant_id = :t AND ration_id = :id
                """
            ),
            {"t": tenant_id, "id": ration_id},
        ).scalar_one()

    assert ration.name == "Grower"
    assert ration.target_stage == "grow-finish"
    assert ration.version == 1
    assert total == APPROVED_INCLUSION_TOTAL


def test_lines_reference_feed_ingredients_not_supply_or_cross_tenant(
    db_engine: Engine,
) -> None:
    tenant_a = _insert_tenant(db_engine, name="A", slug="ration-a")
    tenant_b = _insert_tenant(db_engine, name="B", slug="ration-b")
    feed_a = _insert_feed_item(db_engine, tenant_id=tenant_a, code="CORN-A")
    feed_b = _insert_feed_item(db_engine, tenant_id=tenant_b, code="CORN-B")
    supply = _insert_supply_item(db_engine, tenant_id=tenant_a, code="BUCKET")

    ration_id = uuid.uuid4()
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    INSERT INTO ration (tenant_id, id, name, target_stage, version)
                    VALUES (:tenant_id, :id, 'Grower', 'grow-finish', 1)
                    """
            ),
            {"tenant_id": tenant_a, "id": ration_id},
        )
        conn.execute(
            text(
                """
                    INSERT INTO ration_line (
                        tenant_id, id, ration_id, item_id, pct_inclusion
                    )
                    VALUES (:tenant_id, :id, :ration_id, :item_id, 100)
                    """
            ),
            {
                "tenant_id": tenant_a,
                "id": uuid.uuid4(),
                "ration_id": ration_id,
                "item_id": supply,
            },
        )

    ration_id = uuid.uuid4()
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    INSERT INTO ration (tenant_id, id, name, target_stage, version)
                    VALUES (:tenant_id, :id, 'Grower', 'grow-finish', 2)
                    """
            ),
            {"tenant_id": tenant_a, "id": ration_id},
        )
        conn.execute(
            text(
                """
                    INSERT INTO ration_line (
                        tenant_id, id, ration_id, item_id, pct_inclusion
                    )
                    VALUES (:tenant_id, :id, :ration_id, :item_id, 100)
                    """
            ),
            {
                "tenant_id": tenant_a,
                "id": uuid.uuid4(),
                "ration_id": ration_id,
                "item_id": feed_b,
            },
        )

    # Positive control: same-tenant feed ingredient succeeds.
    _insert_ration_with_lines(
        db_engine,
        tenant_id=tenant_a,
        name="Grower",
        target_stage="grow-finish",
        version=3,
        lines=[(feed_a, Decimal("100.0000"))],
    )


def test_inclusion_total_must_equal_approved_constraint(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Totals", slug="ration-totals")
    corn = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN-T")
    soy = _insert_feed_item(db_engine, tenant_id=tenant_id, code="SOY-T")

    with pytest.raises(IntegrityError):
        _insert_ration_with_lines(
            db_engine,
            tenant_id=tenant_id,
            name="Under",
            target_stage="wean",
            version=1,
            lines=[(corn, Decimal("40.0000")), (soy, Decimal("40.0000"))],
        )

    with pytest.raises(IntegrityError):
        _insert_ration_with_lines(
            db_engine,
            tenant_id=tenant_id,
            name="Over",
            target_stage="wean",
            version=1,
            lines=[(corn, Decimal("60.0000")), (soy, Decimal("50.0000"))],
        )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    INSERT INTO ration (tenant_id, id, name, target_stage, version)
                    VALUES (:tenant_id, :id, 'Empty', 'wean', 1)
                    """
            ),
            {"tenant_id": tenant_id, "id": uuid.uuid4()},
        )


def test_version_and_line_percentages_are_immutable(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Immutable", slug="ration-imm")
    corn = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN-I")
    ration_id = _insert_ration_with_lines(
        db_engine,
        tenant_id=tenant_id,
        name="Starter",
        target_stage="wean",
        version=1,
        lines=[(corn, Decimal("100.0000"))],
    )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    UPDATE ration
                    SET version = 2
                    WHERE tenant_id = :tenant_id AND id = :id
                    """
            ),
            {"tenant_id": tenant_id, "id": ration_id},
        )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    UPDATE ration_line
                    SET pct_inclusion = 99.0000
                    WHERE tenant_id = :tenant_id AND ration_id = :ration_id
                    """
            ),
            {"tenant_id": tenant_id, "ration_id": ration_id},
        )

    # New version is the allowed change path.
    _insert_ration_with_lines(
        db_engine,
        tenant_id=tenant_id,
        name="Starter",
        target_stage="wean",
        version=2,
        lines=[(corn, Decimal("100.0000"))],
    )


def test_duplicate_name_version_and_duplicate_ingredient_line_rejected(
    db_engine: Engine,
) -> None:
    tenant_id = _insert_tenant(db_engine, name="Dupes", slug="ration-dupes")
    corn = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN-D")
    soy = _insert_feed_item(db_engine, tenant_id=tenant_id, code="SOY-D")

    _insert_ration_with_lines(
        db_engine,
        tenant_id=tenant_id,
        name="Finisher",
        target_stage="grow-finish",
        version=1,
        lines=[(corn, Decimal("70.0000")), (soy, Decimal("30.0000"))],
    )

    with pytest.raises(IntegrityError):
        _insert_ration_with_lines(
            db_engine,
            tenant_id=tenant_id,
            name="Finisher",
            target_stage="grow-finish",
            version=1,
            lines=[(corn, Decimal("100.0000"))],
        )

    ration_id = uuid.uuid4()
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    INSERT INTO ration (tenant_id, id, name, target_stage, version)
                    VALUES (:tenant_id, :id, 'Blend', 'grow-finish', 1)
                    """
            ),
            {"tenant_id": tenant_id, "id": ration_id},
        )
        for pct in (Decimal("50.0000"), Decimal("50.0000")):
            conn.execute(
                text(
                    """
                        INSERT INTO ration_line (
                            tenant_id, id, ration_id, item_id, pct_inclusion
                        )
                        VALUES (
                            :tenant_id, :id, :ration_id, :item_id, :pct_inclusion
                        )
                        """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": uuid.uuid4(),
                    "ration_id": ration_id,
                    "item_id": corn,
                    "pct_inclusion": pct,
                },
            )


def test_ration_constraints_indexes_and_triggers_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    assert {RATION_TABLE, RATION_LINE_TABLE}.issubset(inspector.get_table_names())

    ration_checks = {ck["name"] for ck in inspector.get_check_constraints(RATION_TABLE) if ck["name"]}
    line_checks = {ck["name"] for ck in inspector.get_check_constraints(RATION_LINE_TABLE) if ck["name"]}
    assert RATION_CHECK_NAMES.issubset(ration_checks)
    assert LINE_CHECK_NAMES.issubset(line_checks)

    line_indexes = {idx["name"] for idx in inspector.get_indexes(RATION_LINE_TABLE)}
    assert {
        "ix_ration_line_tenant_id_ration_id",
        "ix_ration_line_tenant_id_item_id",
        "uq_ration_line_tenant_id_ration_id_item_id",
    }.issubset(line_indexes)

    with db_engine.connect() as conn:
        triggers = {
            row.trigger_name
            for row in conn.execute(
                text(
                    """
                    SELECT tgname AS trigger_name
                    FROM pg_trigger
                    WHERE NOT tgisinternal
                      AND tgrelid IN (
                        'ration'::regclass,
                        'ration_line'::regclass
                      )
                    """
                )
            )
        }
    assert {
        IMMUTABLE_RATION_TRIGGER,
        IMMUTABLE_LINE_TRIGGER,
        INCLUSION_RATION_TRIGGER,
        INCLUSION_LINE_TRIGGER,
    }.issubset(triggers)

    orm_ration = Base.metadata.tables[RATION_TABLE]
    orm_line = Base.metadata.tables[RATION_LINE_TABLE]
    orm_ration_checks = {c.name for c in orm_ration.constraints if isinstance(c, CheckConstraint) and c.name}
    orm_line_checks = {c.name for c in orm_line.constraints if isinstance(c, CheckConstraint) and c.name}
    assert RATION_CHECK_NAMES.issubset(orm_ration_checks)
    assert LINE_CHECK_NAMES.issubset(orm_line_checks)


def test_alembic_downgrade_and_upgrade_preserves_ration_tables() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            assert {RATION_TABLE, RATION_LINE_TABLE}.issubset(inspect(engine).get_table_names())

            command.downgrade(cfg, "0008_fr24_soft_deactivate_items")
            tables = set(inspect(engine).get_table_names())
            assert RATION_TABLE not in tables
            assert RATION_LINE_TABLE not in tables

            command.upgrade(cfg, "head")
            assert {RATION_TABLE, RATION_LINE_TABLE}.issubset(inspect(engine).get_table_names())
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
