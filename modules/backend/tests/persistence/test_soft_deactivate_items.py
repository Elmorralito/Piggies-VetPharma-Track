"""FR-2.4 — soft-deactivate inventory items against real PostgreSQL."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.infrastructure.persistence.repositories import (
    SqlAlchemyInventoryItemRepository,
)

ACTIVE_LIST_INDEX = "ix_inventory_item_tenant_id_active"
NO_HARD_DELETE_TRIGGER = "trg_inventory_item_no_hard_delete"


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
    name: str = "Supply",
    base_uom: str = "kg",
    is_active: bool = True,
    item_id: uuid.UUID | None = None,
) -> uuid.UUID:
    item_id = item_id or uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom, is_active
                )
                VALUES (
                    :tenant_id, :id, :code, :name, :item_class, :base_uom, :is_active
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
                "is_active": is_active,
            },
        )
    return item_id


def test_active_list_index_and_hard_delete_trigger_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    indexes = {index["name"] for index in inspector.get_indexes("inventory_item")}
    assert ACTIVE_LIST_INDEX in indexes

    with db_engine.begin() as conn:
        trigger_names = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT tgname
                    FROM pg_trigger
                    WHERE tgrelid = 'inventory_item'::regclass
                      AND NOT tgisinternal
                    """
                )
            )
        }
    assert NO_HARD_DELETE_TRIGGER in trigger_names


def test_hard_delete_inventory_item_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    item_id = _insert_supply_item(db_engine, tenant_id=tenant_id, code="BAGS")

    with pytest.raises((IntegrityError, DBAPIError)), db_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM inventory_item WHERE tenant_id = :tenant_id AND id = :id"),
            {"tenant_id": tenant_id, "id": item_id},
        )

    with db_engine.begin() as conn:
        remaining = conn.execute(
            text("SELECT COUNT(*) FROM inventory_item WHERE id = :id"),
            {"id": item_id},
        ).scalar_one()
    assert remaining == 1


def test_soft_deactivate_preserves_row_for_audit(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    item_id = _insert_supply_item(db_engine, tenant_id=tenant_id, code="BAGS")

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as session:
        repo = SqlAlchemyInventoryItemRepository(session)
        deactivated = repo.deactivate(tenant_id=tenant_id, item_id=item_id)
        session.commit()
        assert deactivated is not None
        assert deactivated.is_active is False

        loaded = repo.get(tenant_id=tenant_id, item_id=item_id)
        assert loaded is not None
        assert loaded.is_active is False
        assert loaded.code == "BAGS"


def test_list_for_tenant_excludes_inactive_by_default(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    _insert_supply_item(db_engine, tenant_id=tenant_id, code="ACTIVE-1", name="Active")
    inactive_id = _insert_supply_item(
        db_engine,
        tenant_id=tenant_id,
        code="INACTIVE-1",
        name="Inactive",
        is_active=False,
    )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as session:
        repo = SqlAlchemyInventoryItemRepository(session)
        active_only = repo.list_for_tenant(tenant_id=tenant_id)
        assert [item.code for item in active_only] == ["ACTIVE-1"]

        including_inactive = repo.list_for_tenant(tenant_id=tenant_id, include_inactive=True)
        assert [item.code for item in including_inactive] == ["ACTIVE-1", "INACTIVE-1"]
        assert {item.id for item in including_inactive} >= {inactive_id}


def test_alembic_downgrade_and_upgrade_preserves_soft_deactivate_controls() -> None:
    """Prove FR-2.4 revision upgrades/downgrades index and delete-guard trigger."""
    import os

    from alembic import command
    from sqlalchemy import create_engine, inspect
    from testcontainers.community.postgres import PostgresContainer

    from support.alembic_config import make_alembic_config, psycopg_url

    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            indexes = {index["name"] for index in inspect(engine).get_indexes("inventory_item")}
            assert ACTIVE_LIST_INDEX in indexes
            with engine.begin() as conn:
                triggers = {
                    row[0]
                    for row in conn.execute(
                        text(
                            """
                            SELECT tgname
                            FROM pg_trigger
                            WHERE tgrelid = 'inventory_item'::regclass
                              AND NOT tgisinternal
                            """
                        )
                    )
                }
            assert NO_HARD_DELETE_TRIGGER in triggers

            command.downgrade(cfg, "0007_fr23_uom_conversions")
            indexes_after = {index["name"] for index in inspect(engine).get_indexes("inventory_item")}
            assert ACTIVE_LIST_INDEX not in indexes_after
            with engine.begin() as conn:
                triggers_after = {
                    row[0]
                    for row in conn.execute(
                        text(
                            """
                            SELECT tgname
                            FROM pg_trigger
                            WHERE tgrelid = 'inventory_item'::regclass
                              AND NOT tgisinternal
                            """
                        )
                    )
                }
            assert NO_HARD_DELETE_TRIGGER not in triggers_after

            command.upgrade(cfg, "head")
            indexes_restored = {index["name"] for index in inspect(engine).get_indexes("inventory_item")}
            assert ACTIVE_LIST_INDEX in indexes_restored
            with engine.begin() as conn:
                triggers_restored = {
                    row[0]
                    for row in conn.execute(
                        text(
                            """
                            SELECT tgname
                            FROM pg_trigger
                            WHERE tgrelid = 'inventory_item'::regclass
                              AND NOT tgisinternal
                            """
                        )
                    )
                }
            assert NO_HARD_DELETE_TRIGGER in triggers_restored
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
