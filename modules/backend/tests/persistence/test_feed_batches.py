"""FR-2.6 — mill feed batches traced without conflating barn stock."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime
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

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT
from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

FEED_BATCH_TABLE = "feed_batch"
IMMUTABLE_TRIGGER = "trg_feed_batch_immutable"
BATCH_CHECK_NAMES = frozenset(
    {
        "ck_feed_batch_lot_code_nonempty",
        "ck_feed_batch_quantity_positive",
        "ck_feed_batch_quantity_uom_nonempty",
    }
)
# Structural proof that mill production is not barn inventory.
BARN_STOCK_COLUMNS = frozenset(
    {
        "bin_id",
        "location_id",
        "site_id",
        "barn_id",
        "pen_id",
        "balance",
        "quantity_on_hand",
        "remaining_quantity",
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
                "item_class": ITEM_CLASS_FEED_INGREDIENT,
                "base_uom": "kg",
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


def _insert_ration(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    name: str = "Grower",
    version: int = 1,
) -> uuid.UUID:
    ration_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO ration (tenant_id, id, name, target_stage, version)
                VALUES (:tenant_id, :id, :name, 'grow-finish', :version)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": ration_id,
                "name": name,
                "version": version,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO ration_line (
                    tenant_id, id, ration_id, item_id, pct_inclusion
                )
                VALUES (
                    :tenant_id, :id, :ration_id, :item_id, 100
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "ration_id": ration_id,
                "item_id": item_id,
            },
        )
    return ration_id


def _insert_feed_batch(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    ration_id: uuid.UUID,
    lot_code: str,
    quantity: Decimal = Decimal("2500.000000"),
    quantity_uom: str = "kg",
    produced_at: datetime | None = None,
    batch_id: uuid.UUID | None = None,
) -> uuid.UUID:
    batch_id = batch_id or uuid.uuid4()
    produced_at = produced_at or datetime(2026, 9, 10, 14, 30, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO feed_batch (
                    tenant_id, id, ration_id, lot_code,
                    quantity, quantity_uom, produced_at
                )
                VALUES (
                    :tenant_id, :id, :ration_id, :lot_code,
                    :quantity, :quantity_uom, :produced_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": batch_id,
                "ration_id": ration_id,
                "lot_code": lot_code,
                "quantity": quantity,
                "quantity_uom": quantity_uom,
                "produced_at": produced_at,
            },
        )
    return batch_id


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


def test_stores_ration_version_lot_quantity_and_produced_at(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Mill Trace", slug="mill-trace")
    corn = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN-B")
    ration_id = _insert_ration(db_engine, tenant_id=tenant_id, item_id=corn)
    produced_at = datetime(2026, 9, 10, 8, 0, tzinfo=UTC)

    batch_id = _insert_feed_batch(
        db_engine,
        tenant_id=tenant_id,
        ration_id=ration_id,
        lot_code="MILL-2026-0910-A",
        quantity=Decimal("1800.500000"),
        quantity_uom="kg",
        produced_at=produced_at,
    )

    with db_engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT ration_id, lot_code, quantity, quantity_uom, produced_at
                FROM feed_batch
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": batch_id},
        ).one()

    assert row.ration_id == ration_id
    assert row.lot_code == "MILL-2026-0910-A"
    assert row.quantity == Decimal("1800.500000")
    assert row.quantity_uom == "kg"
    assert row.produced_at == produced_at


def test_rejects_cross_tenant_ration_and_duplicate_lot_code(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Batch A", slug="batch-a")
    tenant_b = _insert_tenant(db_engine, name="Batch B", slug="batch-b")
    corn_a = _insert_feed_item(db_engine, tenant_id=tenant_a, code="CORN-A")
    corn_b = _insert_feed_item(db_engine, tenant_id=tenant_b, code="CORN-B2")
    ration_a = _insert_ration(db_engine, tenant_id=tenant_a, item_id=corn_a, name="A")
    ration_b = _insert_ration(db_engine, tenant_id=tenant_b, item_id=corn_b, name="B")

    with pytest.raises(IntegrityError):
        _insert_feed_batch(
            db_engine,
            tenant_id=tenant_a,
            ration_id=ration_b,
            lot_code="CROSS-TENANT",
        )

    _insert_feed_batch(
        db_engine,
        tenant_id=tenant_a,
        ration_id=ration_a,
        lot_code="LOT-DUP",
    )
    with pytest.raises(IntegrityError):
        _insert_feed_batch(
            db_engine,
            tenant_id=tenant_a,
            ration_id=ration_a,
            lot_code="LOT-DUP",
        )


def test_rejects_non_positive_quantity_and_blank_lot_or_uom(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Checks", slug="batch-checks")
    corn = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN-C")
    ration_id = _insert_ration(db_engine, tenant_id=tenant_id, item_id=corn)

    with pytest.raises(IntegrityError):
        _insert_feed_batch(
            db_engine,
            tenant_id=tenant_id,
            ration_id=ration_id,
            lot_code="ZERO",
            quantity=Decimal("0"),
        )

    with pytest.raises(IntegrityError):
        _insert_feed_batch(
            db_engine,
            tenant_id=tenant_id,
            ration_id=ration_id,
            lot_code="   ",
        )

    with pytest.raises(IntegrityError):
        _insert_feed_batch(
            db_engine,
            tenant_id=tenant_id,
            ration_id=ration_id,
            lot_code="UOM-BLANK",
            quantity_uom="  ",
        )


def test_production_facts_are_immutable(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Immutable Batch", slug="batch-imm")
    corn = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN-I")
    ration_id = _insert_ration(db_engine, tenant_id=tenant_id, item_id=corn)
    batch_id = _insert_feed_batch(
        db_engine,
        tenant_id=tenant_id,
        ration_id=ration_id,
        lot_code="IMM-1",
    )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE feed_batch
                SET quantity = 1
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": batch_id},
        )


def test_schema_has_no_barn_location_or_balance_columns(db_engine: Engine) -> None:
    """Mill production must not look like on-hand barn stock."""
    inspector = inspect(db_engine)
    columns = {col["name"] for col in inspector.get_columns(FEED_BATCH_TABLE)}
    assert BARN_STOCK_COLUMNS.isdisjoint(columns)
    assert {
        "ration_id",
        "lot_code",
        "quantity",
        "quantity_uom",
        "produced_at",
    }.issubset(columns)

    # No FK from feed_batch into the site→bin hierarchy.
    referred = {fk["referred_table"] for fk in inspector.get_foreign_keys(FEED_BATCH_TABLE)}
    assert referred == {"tenant", "ration"}
    assert {"site", "barn", "pen", "bin"}.isdisjoint(referred)


def test_feed_batch_constraints_indexes_and_triggers_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    assert FEED_BATCH_TABLE in inspector.get_table_names()

    checks = {ck["name"] for ck in inspector.get_check_constraints(FEED_BATCH_TABLE) if ck["name"]}
    assert BATCH_CHECK_NAMES.issubset(checks)

    indexes = {idx["name"] for idx in inspector.get_indexes(FEED_BATCH_TABLE)}
    assert {
        "ix_feed_batch_tenant_id_ration_id",
        "ix_feed_batch_tenant_id_produced_at",
        "uq_feed_batch_tenant_id_lot_code",
    }.issubset(indexes)

    with db_engine.connect() as conn:
        triggers = {
            row.trigger_name
            for row in conn.execute(
                text(
                    """
                    SELECT tgname AS trigger_name
                    FROM pg_trigger
                    WHERE NOT tgisinternal
                      AND tgrelid = 'feed_batch'::regclass
                    """
                )
            )
        }
    assert IMMUTABLE_TRIGGER in triggers

    orm_table = Base.metadata.tables[FEED_BATCH_TABLE]
    orm_checks = {c.name for c in orm_table.constraints if isinstance(c, CheckConstraint) and c.name}
    assert BATCH_CHECK_NAMES.issubset(orm_checks)


def test_alembic_downgrade_and_upgrade_preserves_feed_batch() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            assert FEED_BATCH_TABLE in inspect(engine).get_table_names()

            command.downgrade(cfg, "0009_fr25_feed_rations")
            assert FEED_BATCH_TABLE not in set(inspect(engine).get_table_names())

            command.upgrade(cfg, "head")
            assert FEED_BATCH_TABLE in inspect(engine).get_table_names()
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
