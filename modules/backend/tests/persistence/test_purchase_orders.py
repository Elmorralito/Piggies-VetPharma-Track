"""FR-3.1 — supplier purchase orders and priced lines."""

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

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

SUPPLIER_TABLE = "supplier"
PO_TABLE = "purchase_order"
PO_LINE_TABLE = "purchase_order_line"

# Header status must be derived — never a writable competing column.
FORBIDDEN_STATUS_COLUMNS = frozenset(
    {
        "status",
        "header_status",
        "po_status",
        "order_status",
    }
)

SUPPLIER_CHECK_NAMES = frozenset(
    {
        "ck_supplier_code_nonempty",
        "ck_supplier_name_nonempty",
    }
)
PO_CHECK_NAMES = frozenset({"ck_purchase_order_po_number_nonempty"})
PO_LINE_CHECK_NAMES = frozenset(
    {
        "ck_purchase_order_line_line_number_positive",
        "ck_purchase_order_line_qty_ordered_positive",
        "ck_purchase_order_line_qty_uom_nonempty",
        "ck_purchase_order_line_unit_cost_non_negative",
        "ck_purchase_order_line_currency_iso4217",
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


def _insert_site(engine: Engine, *, tenant_id: uuid.UUID, code: str = "SITE-1") -> uuid.UUID:
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO site (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": site_id,
                "code": code,
                "name": code,
            },
        )
    return site_id


def _insert_item(engine: Engine, *, tenant_id: uuid.UUID, code: str) -> uuid.UUID:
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
                "base_uom": "ea",
            },
        )
    return item_id


def _insert_supplier(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str = "SUP-1",
    name: str = "Acme Feeds",
) -> uuid.UUID:
    supplier_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO supplier (tenant_id, id, code, name)
                VALUES (:tenant_id, :id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": supplier_id,
                "code": code,
                "name": name,
            },
        )
    return supplier_id


def _insert_purchase_order(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    supplier_id: uuid.UUID,
    destination_site_id: uuid.UUID,
    po_number: str = "PO-1001",
    confirmed_at: datetime | None = None,
) -> uuid.UUID:
    po_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO purchase_order (
                    tenant_id, id, supplier_id, destination_site_id,
                    po_number, confirmed_at
                )
                VALUES (
                    :tenant_id, :id, :supplier_id, :destination_site_id,
                    :po_number, :confirmed_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": po_id,
                "supplier_id": supplier_id,
                "destination_site_id": destination_site_id,
                "po_number": po_number,
                "confirmed_at": confirmed_at,
            },
        )
    return po_id


def _insert_po_line(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    purchase_order_id: uuid.UUID,
    item_id: uuid.UUID,
    line_number: int = 1,
    qty_ordered: Decimal = Decimal("100.000000"),
    qty_uom: str = "ea",
    unit_cost: Decimal = Decimal("12.500000"),
    currency: str = "USD",
    cancelled_at: datetime | None = None,
) -> uuid.UUID:
    line_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO purchase_order_line (
                    tenant_id, id, purchase_order_id, line_number, item_id,
                    qty_ordered, qty_uom, unit_cost, currency, cancelled_at
                )
                VALUES (
                    :tenant_id, :id, :purchase_order_id, :line_number, :item_id,
                    :qty_ordered, :qty_uom, :unit_cost, :currency, :cancelled_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": line_id,
                "purchase_order_id": purchase_order_id,
                "line_number": line_number,
                "item_id": item_id,
                "qty_ordered": qty_ordered,
                "qty_uom": qty_uom,
                "unit_cost": unit_cost,
                "currency": currency,
                "cancelled_at": cancelled_at,
            },
        )
    return line_id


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


def test_po_belongs_to_supplier_and_destination_site_with_priced_lines(
    db_engine: Engine,
) -> None:
    tenant_id = _insert_tenant(db_engine, name="Procure", slug="procure")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="GLOVES")
    confirmed_at = datetime(2026, 9, 11, 15, 0, tzinfo=UTC)

    po_id = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        po_number="PO-2001",
        confirmed_at=confirmed_at,
    )
    line_id = _insert_po_line(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_id=po_id,
        item_id=item_id,
        qty_ordered=Decimal("250.000000"),
        unit_cost=Decimal("3.450000"),
        currency="USD",
    )

    with db_engine.connect() as conn:
        po = conn.execute(
            text(
                """
                SELECT supplier_id, destination_site_id, po_number, confirmed_at
                FROM purchase_order
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": po_id},
        ).one()
        line = conn.execute(
            text(
                """
                SELECT item_id, qty_ordered, qty_uom, unit_cost, currency, cancelled_at
                FROM purchase_order_line
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": line_id},
        ).one()

    assert po.supplier_id == supplier_id
    assert po.destination_site_id == site_id
    assert po.po_number == "PO-2001"
    assert po.confirmed_at == confirmed_at
    assert line.item_id == item_id
    assert line.qty_ordered == Decimal("250.000000")
    assert line.qty_uom == "ea"
    assert line.unit_cost == Decimal("3.450000")
    assert line.currency == "USD"
    assert line.cancelled_at is None


def test_header_has_no_writable_status_column(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    columns = {col["name"] for col in inspector.get_columns(PO_TABLE)}
    assert FORBIDDEN_STATUS_COLUMNS.isdisjoint(columns)
    assert {"supplier_id", "destination_site_id", "po_number", "confirmed_at"}.issubset(columns)


def test_rejects_cross_tenant_supplier_site_and_item(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="PO A", slug="po-a")
    tenant_b = _insert_tenant(db_engine, name="PO B", slug="po-b")
    site_a = _insert_site(db_engine, tenant_id=tenant_a, code="A1")
    site_b = _insert_site(db_engine, tenant_id=tenant_b, code="B1")
    supplier_a = _insert_supplier(db_engine, tenant_id=tenant_a, code="SA")
    supplier_b = _insert_supplier(db_engine, tenant_id=tenant_b, code="SB")
    item_a = _insert_item(db_engine, tenant_id=tenant_a, code="ITEM-A")
    item_b = _insert_item(db_engine, tenant_id=tenant_b, code="ITEM-B")

    with pytest.raises(IntegrityError):
        _insert_purchase_order(
            db_engine,
            tenant_id=tenant_a,
            supplier_id=supplier_b,
            destination_site_id=site_a,
            po_number="CROSS-SUP",
        )

    with pytest.raises(IntegrityError):
        _insert_purchase_order(
            db_engine,
            tenant_id=tenant_a,
            supplier_id=supplier_a,
            destination_site_id=site_b,
            po_number="CROSS-SITE",
        )

    po_id = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_a,
        supplier_id=supplier_a,
        destination_site_id=site_a,
        po_number="CROSS-ITEM",
    )
    with pytest.raises(IntegrityError):
        _insert_po_line(
            db_engine,
            tenant_id=tenant_a,
            purchase_order_id=po_id,
            item_id=item_b,
        )

    # Sanity: same-tenant item succeeds.
    _insert_po_line(
        db_engine,
        tenant_id=tenant_a,
        purchase_order_id=po_id,
        item_id=item_a,
    )


def test_rejects_duplicate_po_number_and_line_number(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Dupes", slug="po-dupes")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="NEEDLE")

    _insert_purchase_order(
        db_engine,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        po_number="PO-DUP",
    )
    with pytest.raises(IntegrityError):
        _insert_purchase_order(
            db_engine,
            tenant_id=tenant_id,
            supplier_id=supplier_id,
            destination_site_id=site_id,
            po_number="PO-DUP",
        )

    po_id = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        po_number="PO-LINES",
    )
    _insert_po_line(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_id=po_id,
        item_id=item_id,
        line_number=1,
    )
    with pytest.raises(IntegrityError):
        _insert_po_line(
            db_engine,
            tenant_id=tenant_id,
            purchase_order_id=po_id,
            item_id=item_id,
            line_number=1,
        )


def test_rejects_invalid_qty_cost_currency_and_blank_codes(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Checks", slug="po-checks")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="SYRINGE")
    po_id = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
    )

    with pytest.raises(IntegrityError):
        _insert_po_line(
            db_engine,
            tenant_id=tenant_id,
            purchase_order_id=po_id,
            item_id=item_id,
            line_number=1,
            qty_ordered=Decimal("0"),
        )

    with pytest.raises(IntegrityError):
        _insert_po_line(
            db_engine,
            tenant_id=tenant_id,
            purchase_order_id=po_id,
            item_id=item_id,
            line_number=2,
            unit_cost=Decimal("-0.01"),
        )

    with pytest.raises(IntegrityError):
        _insert_po_line(
            db_engine,
            tenant_id=tenant_id,
            purchase_order_id=po_id,
            item_id=item_id,
            line_number=3,
            currency="usd",
        )

    with pytest.raises(IntegrityError):
        _insert_po_line(
            db_engine,
            tenant_id=tenant_id,
            purchase_order_id=po_id,
            item_id=item_id,
            line_number=4,
            qty_uom="  ",
        )

    with pytest.raises(IntegrityError):
        _insert_supplier(db_engine, tenant_id=tenant_id, code="   ", name="Blank")

    with pytest.raises(IntegrityError):
        _insert_purchase_order(
            db_engine,
            tenant_id=tenant_id,
            supplier_id=supplier_id,
            destination_site_id=site_id,
            po_number="  ",
        )


def test_line_cancellation_is_explicit_timestamp(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Cancel", slug="po-cancel")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="MASK")
    po_id = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
    )
    cancelled_at = datetime(2026, 9, 11, 16, 30, tzinfo=UTC)
    line_id = _insert_po_line(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_id=po_id,
        item_id=item_id,
        cancelled_at=cancelled_at,
    )

    with db_engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT cancelled_at
                FROM purchase_order_line
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": line_id},
        ).one()
    assert row.cancelled_at == cancelled_at


def test_constraints_indexes_and_orm_checks_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    assert {SUPPLIER_TABLE, PO_TABLE, PO_LINE_TABLE}.issubset(inspector.get_table_names())

    supplier_checks = {ck["name"] for ck in inspector.get_check_constraints(SUPPLIER_TABLE) if ck["name"]}
    assert SUPPLIER_CHECK_NAMES.issubset(supplier_checks)

    po_checks = {ck["name"] for ck in inspector.get_check_constraints(PO_TABLE) if ck["name"]}
    assert PO_CHECK_NAMES.issubset(po_checks)

    line_checks = {ck["name"] for ck in inspector.get_check_constraints(PO_LINE_TABLE) if ck["name"]}
    assert PO_LINE_CHECK_NAMES.issubset(line_checks)

    po_indexes = {idx["name"] for idx in inspector.get_indexes(PO_TABLE)}
    assert {
        "ix_purchase_order_tenant_id_supplier_id",
        "ix_purchase_order_tenant_id_destination_site_id",
        "uq_purchase_order_tenant_id_po_number",
    }.issubset(po_indexes)

    line_indexes = {idx["name"] for idx in inspector.get_indexes(PO_LINE_TABLE)}
    assert {
        "ix_po_line_tenant_id_purchase_order_id",
        "ix_po_line_tenant_id_item_id",
        "uq_po_line_tenant_po_line_number",
    }.issubset(line_indexes)

    referred_po = {fk["referred_table"] for fk in inspector.get_foreign_keys(PO_TABLE)}
    assert referred_po == {"tenant", "supplier", "site", "purchase_request", "app_user"}

    referred_line = {fk["referred_table"] for fk in inspector.get_foreign_keys(PO_LINE_TABLE)}
    assert referred_line == {"purchase_order", "inventory_item"}

    for table_name, expected in (
        (SUPPLIER_TABLE, SUPPLIER_CHECK_NAMES),
        (PO_TABLE, PO_CHECK_NAMES),
        (PO_LINE_TABLE, PO_LINE_CHECK_NAMES),
    ):
        orm_table = Base.metadata.tables[table_name]
        orm_checks = {c.name for c in orm_table.constraints if isinstance(c, CheckConstraint) and c.name}
        assert expected.issubset(orm_checks)


def test_alembic_downgrade_and_upgrade_preserves_procurement() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            names = set(inspect(engine).get_table_names())
            assert {SUPPLIER_TABLE, PO_TABLE, PO_LINE_TABLE}.issubset(names)

            command.downgrade(cfg, "0010_fr26_feed_batches")
            names = set(inspect(engine).get_table_names())
            assert {SUPPLIER_TABLE, PO_TABLE, PO_LINE_TABLE}.isdisjoint(names)

            command.upgrade(cfg, "head")
            names = set(inspect(engine).get_table_names())
            assert {SUPPLIER_TABLE, PO_TABLE, PO_LINE_TABLE}.issubset(names)
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
