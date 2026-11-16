"""FR-2.1 — inventory_item and 1:1 subtype extensions against real PostgreSQL."""

from __future__ import annotations

import os
import uuid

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
from sqlalchemy.exc import DBAPIError, IntegrityError
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPPLY,
    STORAGE_CONDITION_AMBIENT,
)
from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

CATALOG_TABLES = frozenset({"inventory_item", "feed_ingredient", "medical_product"})
PRIOR_TABLES = frozenset({"tenant", "app_user", "role", "user_role", "site", "barn", "pen", "bin"})
IMMUTABLE_CLASS_TRIGGER = "trg_inventory_item_immutable_item_class"
REQUIRE_SUBTYPE_TRIGGER = "trg_inventory_item_require_subtype"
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
    name: str = "Item",
    base_uom: str = "kg",
    item_id: uuid.UUID | None = None,
) -> uuid.UUID:
    item_id = item_id or uuid.uuid4()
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


def _insert_feed_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    name: str = "Feed",
    base_uom: str = "kg",
    item_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Insert feed master + subtype in one transaction (deferred subtype check)."""
    item_id = item_id or uuid.uuid4()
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


def _insert_medical_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    name: str = "Medical",
    base_uom: str = "mg",
    item_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Insert medical master + subtype in one transaction (deferred subtype check)."""
    item_id = item_id or uuid.uuid4()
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
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "base_uom": base_uom,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO medical_product (
                    tenant_id, id, item_class,
                    requires_vfd, withdrawal_days, storage_condition
                )
                VALUES (
                    :tenant_id, :id, :item_class,
                    :requires_vfd, :withdrawal_days, :storage_condition
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "requires_vfd": False,
                "withdrawal_days": 0,
                "storage_condition": STORAGE_CONDITION_AMBIENT,
            },
        )
    return item_id


def _catalog_triggers(engine: Engine) -> set[str]:
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT t.tgname
                FROM pg_trigger t
                JOIN pg_class c ON c.oid = t.tgrelid
                WHERE c.relname IN ('inventory_item', 'feed_ingredient', 'medical_product')
                  AND NOT t.tgisinternal
                """
            )
        ).scalars()
        return set(rows)


@pytest.mark.parametrize("table_name", sorted(CATALOG_TABLES))
def test_catalog_tables_require_non_null_tenant_id(db_engine: Engine, table_name: str) -> None:
    columns = {col["name"]: col for col in inspect(db_engine).get_columns(table_name)}
    assert "tenant_id" in columns
    assert columns["tenant_id"]["nullable"] is False


def test_feed_and_medical_subtype_inserts_succeed(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    feed_id = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN", name="Corn")
    medical_id = _insert_medical_item(
        db_engine,
        tenant_id=tenant_id,
        code="TYLAN",
        name="Tylosin",
    )
    supply_id = _insert_supply_item(
        db_engine,
        tenant_id=tenant_id,
        code="GLOVE",
        name="Nitrile gloves",
        base_uom="ea",
    )

    with db_engine.begin() as conn:
        feed_row = conn.execute(
            text("SELECT item_class FROM feed_ingredient WHERE id = :id"),
            {"id": feed_id},
        ).one()
        medical_row = conn.execute(
            text("SELECT item_class FROM medical_product WHERE id = :id"),
            {"id": medical_id},
        ).one()
        supply_exists = conn.execute(
            text("SELECT 1 FROM inventory_item WHERE id = :id"),
            {"id": supply_id},
        ).scalar_one()
    assert feed_row.item_class == ITEM_CLASS_FEED_INGREDIENT
    assert medical_row.item_class == ITEM_CLASS_MEDICAL_PRODUCT
    assert supply_exists == 1


def test_item_code_uniqueness_is_scoped_by_tenant(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    code = "CORN"

    _insert_supply_item(db_engine, tenant_id=tenant_a, code=code)
    _insert_supply_item(db_engine, tenant_id=tenant_b, code=code)

    with pytest.raises(IntegrityError):
        _insert_supply_item(db_engine, tenant_id=tenant_a, code=code)


def test_invalid_item_class_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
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
                "id": uuid.uuid4(),
                "code": "BAD",
                "name": "Bad",
                "item_class": "vaccine",
                "base_uom": "kg",
            },
        )


def test_empty_base_uom_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    with pytest.raises(IntegrityError):
        _insert_supply_item(
            db_engine,
            tenant_id=tenant_id,
            code="BAD-UOM",
            base_uom="   ",
        )


def test_feed_class_without_subtype_is_rejected_at_commit(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    with pytest.raises((IntegrityError, DBAPIError)), db_engine.begin() as conn:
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
                "id": uuid.uuid4(),
                "code": "ORPHAN-FEED",
                "name": "Orphan feed",
                "item_class": ITEM_CLASS_FEED_INGREDIENT,
                "base_uom": "kg",
            },
        )


def test_medical_class_without_subtype_is_rejected_at_commit(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    with pytest.raises((IntegrityError, DBAPIError)), db_engine.begin() as conn:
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
                "id": uuid.uuid4(),
                "code": "ORPHAN-MED",
                "name": "Orphan medical",
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "base_uom": "mg",
            },
        )


def test_feed_subtype_rejects_mismatched_item_class(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    medical_id = _insert_medical_item(db_engine, tenant_id=tenant_id, code="TYLAN")
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO feed_ingredient (tenant_id, id, item_class)
                VALUES (:tenant_id, :id, :item_class)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": medical_id,
                "item_class": ITEM_CLASS_FEED_INGREDIENT,
            },
        )


def test_medical_subtype_rejects_mismatched_item_class(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    feed_id = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN")
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO medical_product (
                    tenant_id, id, item_class,
                    requires_vfd, withdrawal_days, storage_condition
                )
                VALUES (
                    :tenant_id, :id, :item_class,
                    false, 0, :storage_condition
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": feed_id,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "storage_condition": STORAGE_CONDITION_AMBIENT,
            },
        )


def test_cross_tenant_subtype_fk_is_rejected(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    tenant_b = _insert_tenant(db_engine, name="Farm B", slug="farm-b")
    feed_b = _insert_feed_item(db_engine, tenant_id=tenant_b, code="CORN")
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO feed_ingredient (tenant_id, id, item_class)
                VALUES (:tenant_id, :id, :item_class)
                """
            ),
            {
                "tenant_id": tenant_a,
                "id": feed_b,
                "item_class": ITEM_CLASS_FEED_INGREDIENT,
            },
        )


def test_deleting_feed_subtype_while_parent_remains_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    feed_id = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN")
    with pytest.raises((IntegrityError, DBAPIError)), db_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM feed_ingredient WHERE tenant_id = :tenant_id AND id = :id"),
            {"tenant_id": tenant_id, "id": feed_id},
        )


def test_unused_inventory_item_can_be_hard_deleted(db_engine: Engine) -> None:
    """Unused items may be hard-deleted after clearing subtype rows."""
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    feed_id = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN")
    with db_engine.begin() as conn:
        conn.execute(
            text("DELETE FROM feed_ingredient WHERE tenant_id = :tenant_id AND id = :id"),
            {"tenant_id": tenant_id, "id": feed_id},
        )
        conn.execute(
            text("DELETE FROM inventory_item WHERE tenant_id = :tenant_id AND id = :id"),
            {"tenant_id": tenant_id, "id": feed_id},
        )
    with db_engine.begin() as conn:
        remaining = conn.execute(
            text("SELECT COUNT(*) FROM inventory_item WHERE id = :id"),
            {"id": feed_id},
        ).scalar_one()
    assert remaining == 0


def test_item_class_update_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    item_id = _insert_feed_item(db_engine, tenant_id=tenant_id, code="CORN")
    with pytest.raises((IntegrityError, DBAPIError)), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE inventory_item
                SET item_class = :new_class
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "new_class": ITEM_CLASS_MEDICAL_PRODUCT,
            },
        )


def test_reclassification_is_deactivate_and_create(db_engine: Engine) -> None:
    """Reclassification path: soft-deactivate old row, create a new classed item."""
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    old_id = _insert_feed_item(
        db_engine,
        tenant_id=tenant_id,
        code="CORN-V1",
        name="Corn (misclassed)",
    )

    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE inventory_item
                SET is_active = false
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": old_id},
        )

    new_id = _insert_supply_item(
        db_engine,
        tenant_id=tenant_id,
        code="CORN-V2",
        name="Corn bags (supply)",
        base_uom="ea",
    )
    with db_engine.begin() as conn:
        old_active = conn.execute(
            text("SELECT is_active FROM inventory_item WHERE id = :id"),
            {"id": old_id},
        ).scalar_one()
        new_class = conn.execute(
            text("SELECT item_class FROM inventory_item WHERE id = :id"),
            {"id": new_id},
        ).scalar_one()
    assert old_active is False
    assert new_class == ITEM_CLASS_SUPPLY


@pytest.mark.parametrize("table_name", sorted(CATALOG_TABLES))
def test_null_tenant_id_insert_is_rejected(db_engine: Engine, table_name: str) -> None:
    statements = {
        "inventory_item": (
            """
            INSERT INTO inventory_item (
                tenant_id, id, code, name, item_class, base_uom
            )
            VALUES (NULL, :id, :code, :name, :item_class, :base_uom)
            """,
            {
                "id": uuid.uuid4(),
                "code": "broken",
                "name": "Broken",
                "item_class": ITEM_CLASS_SUPPLY,
                "base_uom": "kg",
            },
        ),
        "feed_ingredient": (
            """
            INSERT INTO feed_ingredient (tenant_id, id, item_class)
            VALUES (NULL, :id, :item_class)
            """,
            {"id": uuid.uuid4(), "item_class": ITEM_CLASS_FEED_INGREDIENT},
        ),
        "medical_product": (
            """
            INSERT INTO medical_product (
                tenant_id, id, item_class,
                requires_vfd, withdrawal_days, storage_condition
            )
            VALUES (NULL, :id, :item_class, false, 0, :storage_condition)
            """,
            {
                "id": uuid.uuid4(),
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "storage_condition": STORAGE_CONDITION_AMBIENT,
            },
        ),
    }
    sql, params = statements[table_name]
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(text(sql), params)


def test_orm_constraint_names_match_migrated_database(db_engine: Engine) -> None:
    """Guard ORM↔Alembic constraint-name drift for FR-2.1 tables."""
    inspector = inspect(db_engine)
    assert CATALOG_TABLES.issubset(set(inspector.get_table_names()))

    for table in Base.metadata.sorted_tables:
        if table.name not in CATALOG_TABLES:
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


def test_catalog_invariant_triggers_exist_after_upgrade(db_engine: Engine) -> None:
    triggers = _catalog_triggers(db_engine)
    assert IMMUTABLE_CLASS_TRIGGER in triggers
    assert REQUIRE_SUBTYPE_TRIGGER in triggers
    # 0091 drops the blanket hard-delete block; unused rows may DELETE (app + FKs).
    assert NO_HARD_DELETE_TRIGGER not in triggers
    assert "trg_feed_ingredient_retained" in triggers
    assert "trg_medical_product_retained" in triggers


def test_alembic_downgrade_and_upgrade_preserves_catalog_tables() -> None:
    """Prove FR-2.1 revision upgrades/downgrades and restores invariant triggers."""
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            assert CATALOG_TABLES.issubset(set(inspect(engine).get_table_names()))
            assert IMMUTABLE_CLASS_TRIGGER in _catalog_triggers(engine)

            command.downgrade(cfg, "0004_fr14_site_scoped_roles")
            names_after_fr14 = set(inspect(engine).get_table_names())
            assert CATALOG_TABLES.isdisjoint(names_after_fr14)
            assert PRIOR_TABLES.issubset(names_after_fr14)
            assert IMMUTABLE_CLASS_TRIGGER not in _catalog_triggers(engine)

            command.upgrade(cfg, "head")
            assert CATALOG_TABLES.union(PRIOR_TABLES).issubset(set(inspect(engine).get_table_names()))
            triggers_after_reupgrade = _catalog_triggers(engine)
            assert IMMUTABLE_CLASS_TRIGGER in triggers_after_reupgrade
            assert REQUIRE_SUBTYPE_TRIGGER in triggers_after_reupgrade
            assert NO_HARD_DELETE_TRIGGER not in triggers_after_reupgrade
            assert "trg_feed_ingredient_retained" in triggers_after_reupgrade
            assert "trg_medical_product_retained" in triggers_after_reupgrade
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
