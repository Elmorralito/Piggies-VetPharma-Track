"""FR-3.2 — receive PO lines into inventory_lot + positive input_transaction."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import ReceiptValuation
from piggies_vetpharma_track.application.use_cases.receive_purchase_order_line import (
    ReceivePurchaseOrderLineCommand,
    ReceivePurchaseOrderLineHandler,
)
from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPPLY,
    STORAGE_CONDITION_AMBIENT,
)
from piggies_vetpharma_track.domain.lots import MedicalLotExpiryRequiredError
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_line_receiver import (
    SqlAlchemyPurchaseOrderLineReceiver,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from support.alembic_config import make_alembic_config, psycopg_url

LOT_TABLE = "inventory_lot"
TXN_TABLE = "input_transaction"
FORBIDDEN_BALANCE_COLUMNS = frozenset(
    {
        "quantity_on_hand",
        "qty_on_hand",
        "remaining_qty",
        "balance",
        "stock_balance",
        "on_hand",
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
            {"tenant_id": tenant_id, "id": site_id, "code": code, "name": code},
        )
    return site_id


def _insert_bin_under_site(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
    code: str = "BIN-1",
) -> uuid.UUID:
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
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
                "code": f"B-{code}",
                "name": "Barn",
            },
        )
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
                "code": f"P-{code}",
                "name": "Pen",
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO bin (tenant_id, id, pen_id, code, name)
                VALUES (:tenant_id, :id, :pen_id, :code, :name)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": bin_id,
                "pen_id": pen_id,
                "code": code,
                "name": code,
            },
        )
    return bin_id


def _insert_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    item_class: str = ITEM_CLASS_SUPPLY,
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
                "item_class": item_class,
                "base_uom": "ea",
            },
        )
        if item_class == ITEM_CLASS_MEDICAL_PRODUCT:
            conn.execute(
                text(
                    """
                    INSERT INTO medical_product (
                        tenant_id, id, item_class, requires_vfd,
                        withdrawal_days, storage_condition
                    )
                    VALUES (
                        :tenant_id, :id, :item_class, false,
                        0, :storage_condition
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": item_id,
                    "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                    "storage_condition": STORAGE_CONDITION_AMBIENT,
                },
            )
    return item_id


def _insert_supplier(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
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
                "code": "SUP-1",
                "name": "Acme",
            },
        )
    return supplier_id


def _insert_confirmed_po_line(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
    supplier_id: uuid.UUID,
    item_id: uuid.UUID,
    po_unit_cost: Decimal = Decimal("5.000000"),
) -> uuid.UUID:
    po_id = uuid.uuid4()
    line_id = uuid.uuid4()
    confirmed = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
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
                "destination_site_id": site_id,
                "po_number": f"PO-{line_id.hex[:8]}",
                "confirmed_at": confirmed,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO purchase_order_line (
                    tenant_id, id, purchase_order_id, line_number, item_id,
                    qty_ordered, qty_uom, unit_cost, currency
                )
                VALUES (
                    :tenant_id, :id, :purchase_order_id, 1, :item_id,
                    :qty_ordered, :qty_uom, :unit_cost, :currency
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": line_id,
                "purchase_order_id": po_id,
                "item_id": item_id,
                "qty_ordered": Decimal("100.000000"),
                "qty_uom": "ea",
                "unit_cost": po_unit_cost,
                "currency": "USD",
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


@pytest.fixture
def session_factory(db_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_receive_creates_lot_receipt_and_positive_ledger(
    db_engine: Engine,
    session_factory: sessionmaker[Session],
) -> None:
    tenant_id = _insert_tenant(db_engine, name="Recv", slug="recv-ok")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    bin_id = _insert_bin_under_site(db_engine, tenant_id=tenant_id, site_id=site_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="GLOVES")
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    line_id = _insert_confirmed_po_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_id,
        po_unit_cost=Decimal("5.000000"),
    )

    actual_cost = Decimal("4.750000")
    received_at = datetime(2026, 9, 11, 18, 0, tzinfo=UTC)
    session = session_factory()
    try:
        handler = ReceivePurchaseOrderLineHandler(
            receiver=SqlAlchemyPurchaseOrderLineReceiver(session),
            locations=SqlAlchemyLocationSiteResolver(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        result = handler.handle(
            tenant_id=tenant_id,
            command=ReceivePurchaseOrderLineCommand(
                purchase_order_line_id=line_id,
                bin_id=bin_id,
                valuation=ReceiptValuation(
                    quantity=Decimal("40.000000"),
                    qty_uom="ea",
                    unit_cost=actual_cost,
                    currency="USD",
                ),
                lot_code="LOT-A1",
                received_at=received_at,
            ),
        )
    finally:
        session.close()

    with db_engine.connect() as conn:
        lot = conn.execute(
            text(
                """
                SELECT item_id, bin_id, lot_code, expiry_date
                FROM inventory_lot
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": result.inventory_lot_id},
        ).one()
        receipt = conn.execute(
            text(
                """
                SELECT quantity, unit_cost, currency, inventory_lot_id
                FROM purchase_order_line_receipt
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": result.purchase_order_line_receipt_id},
        ).one()
        txn = conn.execute(
            text(
                """
                SELECT movement_type, quantity, unit_cost, currency, lot_id,
                       purchase_order_line_receipt_id
                FROM input_transaction
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": result.input_transaction_id},
        ).one()

    assert lot.item_id == item_id
    assert lot.bin_id == bin_id
    assert lot.lot_code == "LOT-A1"
    assert lot.expiry_date is None
    assert receipt.quantity == Decimal("40.000000")
    assert receipt.unit_cost == actual_cost
    assert receipt.unit_cost != Decimal("5.000000")
    assert receipt.currency == "USD"
    assert receipt.inventory_lot_id == result.inventory_lot_id
    assert txn.movement_type == "receipt"
    assert txn.quantity == Decimal("40.000000")
    assert txn.unit_cost == actual_cost
    assert txn.currency == "USD"
    assert txn.lot_id == result.inventory_lot_id
    assert txn.purchase_order_line_receipt_id == result.purchase_order_line_receipt_id


def test_medical_receive_requires_expiry(
    db_engine: Engine,
    session_factory: sessionmaker[Session],
) -> None:
    tenant_id = _insert_tenant(db_engine, name="Med", slug="recv-med")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    bin_id = _insert_bin_under_site(db_engine, tenant_id=tenant_id, site_id=site_id)
    item_id = _insert_item(
        db_engine,
        tenant_id=tenant_id,
        code="ABX",
        item_class=ITEM_CLASS_MEDICAL_PRODUCT,
    )
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    line_id = _insert_confirmed_po_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_id,
    )

    session = session_factory()
    try:
        handler = ReceivePurchaseOrderLineHandler(
            receiver=SqlAlchemyPurchaseOrderLineReceiver(session),
            locations=SqlAlchemyLocationSiteResolver(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        with pytest.raises(MedicalLotExpiryRequiredError):
            handler.handle(
                tenant_id=tenant_id,
                command=ReceivePurchaseOrderLineCommand(
                    purchase_order_line_id=line_id,
                    bin_id=bin_id,
                    valuation=ReceiptValuation(
                        quantity=Decimal("10.000000"),
                        qty_uom="ea",
                        unit_cost=Decimal("1.000000"),
                        currency="USD",
                    ),
                    lot_code="MED-1",
                    received_at=datetime(2026, 9, 11, 18, 0, tzinfo=UTC),
                    expiry_date=None,
                ),
            )
        result = handler.handle(
            tenant_id=tenant_id,
            command=ReceivePurchaseOrderLineCommand(
                purchase_order_line_id=line_id,
                bin_id=bin_id,
                valuation=ReceiptValuation(
                    quantity=Decimal("10.000000"),
                    qty_uom="ea",
                    unit_cost=Decimal("1.000000"),
                    currency="USD",
                ),
                lot_code="MED-1",
                received_at=datetime(2026, 9, 11, 18, 0, tzinfo=UTC),
                expiry_date=date(2027, 6, 1),
            ),
        )
    finally:
        session.close()

    with db_engine.connect() as conn:
        expiry = conn.execute(
            text(
                """
                SELECT expiry_date FROM inventory_lot
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": tenant_id, "id": result.inventory_lot_id},
        ).scalar_one()
    assert expiry == date(2027, 6, 1)


def test_injected_failure_after_lot_insert_rolls_back_lot_and_ledger(
    db_engine: Engine,
    session_factory: sessionmaker[Session],
) -> None:
    tenant_id = _insert_tenant(db_engine, name="Fault", slug="recv-fault")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    bin_id = _insert_bin_under_site(db_engine, tenant_id=tenant_id, site_id=site_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="FEED")
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    line_id = _insert_confirmed_po_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_id,
    )

    class _FaultyReceiver(SqlAlchemyPurchaseOrderLineReceiver):
        def receive(self, *, tenant_id: uuid.UUID, request):  # type: ignore[no-untyped-def]
            from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
                PurchaseOrderLine,
            )

            line = self._session.get(
                PurchaseOrderLine,
                (tenant_id, request.purchase_order_line_id),
            )
            assert line is not None
            lot = InventoryLot(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                item_id=line.item_id,
                bin_id=request.bin_id,
                purchase_order_line_id=line.id,
                lot_code=request.lot_code,
                expiry_date=request.expiry_date,
                received_at=request.received_at,
            )
            self._session.add(lot)
            self._session.flush()
            raise RuntimeError("injected failure after lot insert")

    session = session_factory()
    try:
        handler = ReceivePurchaseOrderLineHandler(
            receiver=_FaultyReceiver(session),
            locations=SqlAlchemyLocationSiteResolver(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        with pytest.raises(RuntimeError, match="injected failure"):
            handler.handle(
                tenant_id=tenant_id,
                command=ReceivePurchaseOrderLineCommand(
                    purchase_order_line_id=line_id,
                    bin_id=bin_id,
                    valuation=ReceiptValuation(
                        quantity=Decimal("10.000000"),
                        qty_uom="ea",
                        unit_cost=Decimal("2.000000"),
                        currency="USD",
                    ),
                    lot_code="FAULT-1",
                    received_at=datetime(2026, 9, 11, 18, 0, tzinfo=UTC),
                ),
            )
    finally:
        session.close()

    with db_engine.connect() as conn:
        lots = conn.execute(
            text("SELECT count(*) FROM inventory_lot WHERE tenant_id = :t"),
            {"t": tenant_id},
        ).scalar_one()
        txns = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :t"),
            {"t": tenant_id},
        ).scalar_one()
        receipts = conn.execute(
            text(
                """
                SELECT count(*) FROM purchase_order_line_receipt
                WHERE tenant_id = :t AND purchase_order_line_id = :line
                """
            ),
            {"t": tenant_id, "line": line_id},
        ).scalar_one()
    assert lots == 0
    assert txns == 0
    assert receipts == 0


def test_lot_and_ledger_have_no_writable_balance_columns(db_engine: Engine) -> None:
    inspector = inspect(db_engine)
    for table in (LOT_TABLE, TXN_TABLE, "bin", "inventory_item"):
        columns = {col["name"] for col in inspector.get_columns(table)}
        assert FORBIDDEN_BALANCE_COLUMNS.isdisjoint(columns)


def test_input_transaction_is_append_only(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine, name="Append", slug="recv-append")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    bin_id = _insert_bin_under_site(db_engine, tenant_id=tenant_id, site_id=site_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id, code="NEEDLE")
    supplier_id = _insert_supplier(db_engine, tenant_id=tenant_id)
    line_id = _insert_confirmed_po_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_id,
    )
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        handler = ReceivePurchaseOrderLineHandler(
            receiver=SqlAlchemyPurchaseOrderLineReceiver(session),
            locations=SqlAlchemyLocationSiteResolver(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        result = handler.handle(
            tenant_id=tenant_id,
            command=ReceivePurchaseOrderLineCommand(
                purchase_order_line_id=line_id,
                bin_id=bin_id,
                valuation=ReceiptValuation(
                    quantity=Decimal("3.000000"),
                    qty_uom="ea",
                    unit_cost=Decimal("1.000000"),
                    currency="USD",
                ),
                lot_code="APP-1",
                received_at=datetime(2026, 9, 11, 18, 0, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    UPDATE input_transaction
                    SET quantity = 99
                    WHERE tenant_id = :t AND id = :id
                    """
            ),
            {"t": tenant_id, "id": result.input_transaction_id},
        )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    DELETE FROM input_transaction
                    WHERE tenant_id = :t AND id = :id
                    """
            ),
            {"t": tenant_id, "id": result.input_transaction_id},
        )


def test_alembic_downgrade_and_upgrade_preserves_lots_ledger() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            names = set(inspect(engine).get_table_names())
            assert {LOT_TABLE, TXN_TABLE}.issubset(names)

            command.downgrade(cfg, "0012_fr33_po_line_receipts")
            names = set(inspect(engine).get_table_names())
            assert {LOT_TABLE, TXN_TABLE}.isdisjoint(names)
            receipt_cols = {col["name"] for col in inspect(engine).get_columns("purchase_order_line_receipt")}
            assert "inventory_lot_id" not in receipt_cols

            command.upgrade(cfg, "head")
            names = set(inspect(engine).get_table_names())
            assert {LOT_TABLE, TXN_TABLE}.issubset(names)
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()


def test_location_resolver_still_resolves_bin(
    db_engine: Engine,
    session_factory: sessionmaker[Session],
) -> None:
    tenant_id = _insert_tenant(db_engine, name="Loc", slug="recv-loc")
    site_id = _insert_site(db_engine, tenant_id=tenant_id)
    bin_id = _insert_bin_under_site(db_engine, tenant_id=tenant_id, site_id=site_id)
    session = session_factory()
    try:
        resolved = SqlAlchemyLocationSiteResolver(session).resolve_site_id(
            tenant_id=tenant_id,
            location=LocationScopeRef(bin_id=bin_id),
        )
    finally:
        session.close()
    assert resolved == site_id
