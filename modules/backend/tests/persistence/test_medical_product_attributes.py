"""FR-2.2 — regulated medical-product attributes against real PostgreSQL."""

from __future__ import annotations

import os
import uuid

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
    ITEM_CLASS_MEDICAL_PRODUCT,
    STORAGE_CONDITION_AMBIENT,
    STORAGE_CONDITION_REFRIGERATED,
)
from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

MEDICAL_TABLE = "medical_product"
REQUIRES_VFD_INDEX = "ix_medical_product_tenant_id_requires_vfd"
REGULATED_CHECK_NAMES = frozenset(
    {
        "ck_medical_product_withdrawal_days_nonnegative",
        "ck_medical_product_storage_condition_allowed",
        "ck_medical_product_controlled_schedule_nonempty",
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


def _insert_medical_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    name: str | None = None,
    base_uom: str = "mg",
    requires_vfd: bool = False,
    withdrawal_days: int = 0,
    storage_condition: str = STORAGE_CONDITION_AMBIENT,
    controlled_schedule: str | None = None,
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
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "base_uom": base_uom,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO medical_product (
                    tenant_id, id, item_class,
                    requires_vfd, withdrawal_days, storage_condition, controlled_schedule
                )
                VALUES (
                    :tenant_id, :id, :item_class,
                    :requires_vfd, :withdrawal_days, :storage_condition, :controlled_schedule
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "requires_vfd": requires_vfd,
                "withdrawal_days": withdrawal_days,
                "storage_condition": storage_condition,
                "controlled_schedule": controlled_schedule,
            },
        )
    return item_id


def test_medical_product_stores_regulated_attributes(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    item_id = _insert_medical_item(
        db_engine,
        tenant_id=tenant_id,
        code="TYLAN",
        name="Tylosin",
        requires_vfd=True,
        withdrawal_days=14,
        storage_condition=STORAGE_CONDITION_REFRIGERATED,
        controlled_schedule="C-III",
    )

    with db_engine.begin() as conn:
        row = conn.execute(
            text(
                """
                SELECT requires_vfd, withdrawal_days, storage_condition, controlled_schedule
                FROM medical_product
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": item_id},
        ).one()

    assert row.requires_vfd is True
    assert row.withdrawal_days == 14
    assert row.storage_condition == STORAGE_CONDITION_REFRIGERATED
    assert row.controlled_schedule == "C-III"


def test_negative_withdrawal_days_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    with pytest.raises(IntegrityError):
        _insert_medical_item(
            db_engine,
            tenant_id=tenant_id,
            code="BAD-WD",
            withdrawal_days=-1,
        )


def test_invalid_storage_condition_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    with pytest.raises(IntegrityError):
        _insert_medical_item(
            db_engine,
            tenant_id=tenant_id,
            code="BAD-STOR",
            storage_condition="controlled_room_temperature",
        )


def test_blank_controlled_schedule_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    with pytest.raises(IntegrityError):
        _insert_medical_item(
            db_engine,
            tenant_id=tenant_id,
            code="BAD-SCHED",
            controlled_schedule="   ",
        )


def test_null_controlled_schedule_is_allowed(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    item_id = _insert_medical_item(
        db_engine,
        tenant_id=tenant_id,
        code="OTC",
        controlled_schedule=None,
    )
    with db_engine.begin() as conn:
        schedule = conn.execute(
            text(
                """
                SELECT controlled_schedule FROM medical_product
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": item_id},
        ).scalar_one()
    assert schedule is None


def test_requires_vfd_products_are_queryable_without_app_constants(db_engine: Engine) -> None:
    """VFD-gated products are selected from the stored boolean, not code lists."""
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    vfd_id = _insert_medical_item(
        db_engine,
        tenant_id=tenant_id,
        code="VFD-DRUG",
        requires_vfd=True,
        withdrawal_days=7,
    )
    _insert_medical_item(
        db_engine,
        tenant_id=tenant_id,
        code="OTC-DRUG",
        requires_vfd=False,
        withdrawal_days=0,
        controlled_schedule="II",
    )

    with db_engine.begin() as conn:
        rows = (
            conn.execute(
                text(
                    """
                SELECT id
                FROM medical_product
                WHERE tenant_id = :tenant_id AND requires_vfd
                ORDER BY id
                """
                ),
                {"tenant_id": tenant_id},
            )
            .scalars()
            .all()
        )

    assert rows == [vfd_id]


def test_omitting_required_regulated_fields_is_rejected(db_engine: Engine) -> None:
    """After backfill defaults are dropped, inserts must supply required fields."""
    tenant_id = _insert_tenant(db_engine, name="Farm A", slug="farm-a")
    item_id = uuid.uuid4()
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
                "id": item_id,
                "code": "NO-ATTRS",
                "name": "Missing attrs",
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "base_uom": "mg",
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO medical_product (tenant_id, id, item_class)
                VALUES (:tenant_id, :id, :item_class)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
            },
        )


def test_regulated_check_constraints_and_partial_index_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    check_names = {ck["name"] for ck in inspector.get_check_constraints(MEDICAL_TABLE) if ck["name"]}
    assert REGULATED_CHECK_NAMES.issubset(check_names)

    index_names = {idx["name"] for idx in inspector.get_indexes(MEDICAL_TABLE)}
    assert REQUIRES_VFD_INDEX in index_names

    orm_table = Base.metadata.tables[MEDICAL_TABLE]
    orm_checks = {c.name for c in orm_table.constraints if isinstance(c, CheckConstraint) and c.name is not None}
    assert REGULATED_CHECK_NAMES.issubset(orm_checks)


def test_alembic_downgrade_and_upgrade_preserves_regulated_attributes() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            columns_at_head = {col["name"] for col in inspect(engine).get_columns(MEDICAL_TABLE)}
            assert {
                "requires_vfd",
                "withdrawal_days",
                "storage_condition",
                "controlled_schedule",
            }.issubset(columns_at_head)

            command.downgrade(cfg, "0005_fr21_inventory_items")
            columns_after_fr21 = {col["name"] for col in inspect(engine).get_columns(MEDICAL_TABLE)}
            assert "requires_vfd" not in columns_after_fr21
            assert "withdrawal_days" not in columns_after_fr21
            index_names = {idx["name"] for idx in inspect(engine).get_indexes(MEDICAL_TABLE)}
            assert REQUIRES_VFD_INDEX not in index_names

            command.upgrade(cfg, "head")
            columns_after_reupgrade = {col["name"] for col in inspect(engine).get_columns(MEDICAL_TABLE)}
            assert {
                "requires_vfd",
                "withdrawal_days",
                "storage_condition",
                "controlled_schedule",
            }.issubset(columns_after_reupgrade)
            check_names = {ck["name"] for ck in inspect(engine).get_check_constraints(MEDICAL_TABLE) if ck["name"]}
            assert REGULATED_CHECK_NAMES.issubset(check_names)
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
