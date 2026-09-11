"""FR-3.3 — partial and repeated purchase-order line receipts."""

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
from piggies_vetpharma_track.domain.procurement import (
    LINE_STATUS_FULLY_RECEIVED,
    LINE_STATUS_PARTIALLY_RECEIVED,
    PO_STATUS_FULLY_RECEIVED,
    PO_STATUS_PARTIALLY_RECEIVED,
    PurchaseOrderLineReceiptView,
    derive_line_receiving_status,
    derive_po_header_status,
    is_over_received,
    sum_qty_received,
)
from piggies_vetpharma_track.infrastructure.persistence.models import Base
from support.alembic_config import make_alembic_config, psycopg_url

RECEIPT_TABLE = "purchase_order_line_receipt"

RECEIPT_CHECK_NAMES = frozenset(
    {
        "ck_purchase_order_line_receipt_quantity_positive",
        "ck_purchase_order_line_receipt_qty_uom_nonempty",
        "ck_purchase_order_line_receipt_unit_cost_non_negative",
        "ck_purchase_order_line_receipt_currency_iso4217",
    }
)

FORBIDDEN_STATUS_COLUMNS = frozenset(
    {
        "status",
        "header_status",
        "po_status",
        "order_status",
        "line_status",
        "receiving_status",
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


def _insert_receipt(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    purchase_order_line_id: uuid.UUID,
    quantity: Decimal,
    qty_uom: str = "ea",
    unit_cost: Decimal = Decimal("12.500000"),
    currency: str = "USD",
    received_at: datetime | None = None,
) -> uuid.UUID:
    receipt_id = uuid.uuid4()
    when = received_at or datetime(2026, 9, 11, 18, 0, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO purchase_order_line_receipt (
                    tenant_id, id, purchase_order_line_id, quantity, qty_uom,
                    unit_cost, currency, received_at
                )
                VALUES (
                    :tenant_id, :id, :purchase_order_line_id, :quantity, :qty_uom,
                    :unit_cost, :currency, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": receipt_id,
                "purchase_order_line_id": purchase_order_line_id,
                "quantity": quantity,
                "qty_uom": qty_uom,
                "unit_cost": unit_cost,
                "currency": currency,
                "received_at": when,
            },
        )
    return receipt_id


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


def test_repeated_receipts_sum_to_qty_received(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Receipts", slug="po-receipts")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="BAG")
    confirmed = datetime(2026, 9, 11, 15, 0, tzinfo=UTC)
    po_id = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        confirmed_at=confirmed,
    )
    line_id = _insert_po_line(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_id=po_id,
        item_id=item_id,
        qty_ordered=Decimal("100.000000"),
        unit_cost=Decimal("10.000000"),
    )

    _insert_receipt(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_line_id=line_id,
        quantity=Decimal("40.000000"),
        unit_cost=Decimal("9.750000"),
        received_at=datetime(2026, 9, 11, 16, 0, tzinfo=UTC),
    )
    _insert_receipt(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_line_id=line_id,
        quantity=Decimal("35.000000"),
        unit_cost=Decimal("10.250000"),
        currency="USD",
        received_at=datetime(2026, 9, 12, 10, 0, tzinfo=UTC),
    )

    with db_engine.connect() as conn:
        quantities = [
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT quantity
                    FROM purchase_order_line_receipt
                    WHERE tenant_id = :t AND purchase_order_line_id = :line
                    ORDER BY received_at
                    """
                ),
                {"t": tenant_id, "line": line_id},
            )
        ]
        costs = [
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT unit_cost
                    FROM purchase_order_line_receipt
                    WHERE tenant_id = :t AND purchase_order_line_id = :line
                    ORDER BY received_at
                    """
                ),
                {"t": tenant_id, "line": line_id},
            )
        ]

    qty_received = sum_qty_received(quantities)
    assert qty_received == Decimal("75.000000")
    assert costs == [Decimal("9.750000"), Decimal("10.250000")]
    assert (
        derive_line_receiving_status(
            qty_ordered=Decimal("100.000000"),
            qty_received=qty_received,
        )
        == LINE_STATUS_PARTIALLY_RECEIVED
    )
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100.000000"),
                    qty_received=qty_received,
                ),
            ),
        )
        == PO_STATUS_PARTIALLY_RECEIVED
    )


def test_over_receipt_persists_without_clamp(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Over", slug="po-over")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="FEED")
    confirmed = datetime(2026, 9, 11, 15, 0, tzinfo=UTC)
    po_id = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        confirmed_at=confirmed,
    )
    line_id = _insert_po_line(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_id=po_id,
        item_id=item_id,
        qty_ordered=Decimal("100.000000"),
    )
    _insert_receipt(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_line_id=line_id,
        quantity=Decimal("100.000000"),
    )
    _insert_receipt(
        db_engine,
        tenant_id=tenant_id,
        purchase_order_line_id=line_id,
        quantity=Decimal("25.000000"),
    )

    with db_engine.connect() as conn:
        quantities = [
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT quantity
                    FROM purchase_order_line_receipt
                    WHERE tenant_id = :t AND purchase_order_line_id = :line
                    """
                ),
                {"t": tenant_id, "line": line_id},
            )
        ]

    qty_received = sum_qty_received(quantities)
    assert qty_received == Decimal("125.000000")
    assert is_over_received(qty_ordered=Decimal("100.000000"), qty_received=qty_received)
    assert (
        derive_line_receiving_status(
            qty_ordered=Decimal("100.000000"),
            qty_received=qty_received,
        )
        == LINE_STATUS_FULLY_RECEIVED
    )
    assert (
        derive_po_header_status(
            confirmed_at=confirmed,
            lines=(
                PurchaseOrderLineReceiptView(
                    qty_ordered=Decimal("100.000000"),
                    qty_received=qty_received,
                ),
            ),
        )
        == PO_STATUS_FULLY_RECEIVED
    )


def test_receipt_rejects_cross_tenant_line_and_invalid_values(db_engine: Engine) -> None:
    tenant_a = _insert_tenant(db_engine, name="Rcpt A", slug="rcpt-a")
    tenant_b = _insert_tenant(db_engine, name="Rcpt B", slug="rcpt-b")
    site_a = _insert_site(db_engine, tenant_id=tenant_a, code="A1")
    site_b = _insert_site(db_engine, tenant_id=tenant_b, code="B1")
    supplier_a = _insert_supplier(db_engine, tenant_id=tenant_a, code="SA")
    supplier_b = _insert_supplier(db_engine, tenant_id=tenant_b, code="SB")
    item_a = _insert_item(db_engine, tenant_id=tenant_a, code="ITEM-A")
    item_b = _insert_item(db_engine, tenant_id=tenant_b, code="ITEM-B")

    po_b = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_b,
        supplier_id=supplier_b,
        destination_site_id=site_b,
    )
    line_b = _insert_po_line(
        db_engine,
        tenant_id=tenant_b,
        purchase_order_id=po_b,
        item_id=item_b,
    )

    with pytest.raises(IntegrityError):
        _insert_receipt(
            db_engine,
            tenant_id=tenant_a,
            purchase_order_line_id=line_b,
            quantity=Decimal("1.000000"),
        )

    po_a = _insert_purchase_order(
        db_engine,
        tenant_id=tenant_a,
        supplier_id=supplier_a,
        destination_site_id=site_a,
    )
    line_a = _insert_po_line(
        db_engine,
        tenant_id=tenant_a,
        purchase_order_id=po_a,
        item_id=item_a,
    )

    with pytest.raises(IntegrityError):
        _insert_receipt(
            db_engine,
            tenant_id=tenant_a,
            purchase_order_line_id=line_a,
            quantity=Decimal("0"),
        )

    with pytest.raises(IntegrityError):
        _insert_receipt(
            db_engine,
            tenant_id=tenant_a,
            purchase_order_line_id=line_a,
            quantity=Decimal("1.000000"),
            unit_cost=Decimal("-0.01"),
        )

    with pytest.raises(IntegrityError):
        _insert_receipt(
            db_engine,
            tenant_id=tenant_a,
            purchase_order_line_id=line_a,
            quantity=Decimal("1.000000"),
            currency="usd",
        )

    with pytest.raises(IntegrityError):
        _insert_receipt(
            db_engine,
            tenant_id=tenant_a,
            purchase_order_line_id=line_a,
            quantity=Decimal("1.000000"),
            qty_uom="  ",
        )


def test_receipt_and_line_have_no_writable_status_column(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    receipt_cols = {col["name"] for col in inspector.get_columns(RECEIPT_TABLE)}
    line_cols = {col["name"] for col in inspector.get_columns("purchase_order_line")}
    po_cols = {col["name"] for col in inspector.get_columns("purchase_order")}
    assert FORBIDDEN_STATUS_COLUMNS.isdisjoint(receipt_cols)
    assert FORBIDDEN_STATUS_COLUMNS.isdisjoint(line_cols)
    assert FORBIDDEN_STATUS_COLUMNS.isdisjoint(po_cols)
    assert "qty_received" not in line_cols
    assert {
        "purchase_order_line_id",
        "quantity",
        "qty_uom",
        "unit_cost",
        "currency",
        "received_at",
    }.issubset(receipt_cols)


def test_constraints_indexes_and_orm_checks_exist(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    assert RECEIPT_TABLE in inspector.get_table_names()

    receipt_checks = {ck["name"] for ck in inspector.get_check_constraints(RECEIPT_TABLE) if ck["name"]}
    assert RECEIPT_CHECK_NAMES.issubset(receipt_checks)

    receipt_indexes = {idx["name"] for idx in inspector.get_indexes(RECEIPT_TABLE)}
    assert {
        "ix_po_line_receipt_tenant_id_line_id",
        "ix_po_line_receipt_tenant_id_received_at",
    }.issubset(receipt_indexes)

    referred = {fk["referred_table"] for fk in inspector.get_foreign_keys(RECEIPT_TABLE)}
    assert referred == {"purchase_order_line", "inventory_lot"}

    orm_table = Base.metadata.tables[RECEIPT_TABLE]
    orm_checks = {c.name for c in orm_table.constraints if isinstance(c, CheckConstraint) and c.name}
    assert RECEIPT_CHECK_NAMES.issubset(orm_checks)


def test_alembic_downgrade_and_upgrade_preserves_receipts() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            assert RECEIPT_TABLE in inspect(engine).get_table_names()

            command.downgrade(cfg, "0011_fr31_purchase_orders")
            assert RECEIPT_TABLE not in inspect(engine).get_table_names()
            assert "purchase_order_line" in inspect(engine).get_table_names()

            command.upgrade(cfg, "head")
            assert RECEIPT_TABLE in inspect(engine).get_table_names()
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
