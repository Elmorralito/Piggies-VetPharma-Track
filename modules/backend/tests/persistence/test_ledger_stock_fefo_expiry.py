"""FR-4.2 / FR-4.4 / FR-4.5 — FEFO consume, derived stock, near-expiry scan."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    ConsumeInventoryCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.correct_ledger_entry import (
    CorrectLedgerEntryCommand,
    CorrectLedgerEntryHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.application.use_cases.query_stock import (
    QueryBinContentsCommand,
    QueryStockHandler,
    QueryStockOnHandCommand,
)
from piggies_vetpharma_track.application.use_cases.scan_lots_nearing_expiry import (
    ScanLotsNearingExpiryCommand,
    ScanLotsNearingExpiryHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_FEED_INGREDIENT, ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.ledger import LedgerAlreadyCorrectedError
from piggies_vetpharma_track.domain.lots import InsufficientStockError
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_consumer import (
    SqlAlchemyInventoryConsumer,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_corrector import (
    SqlAlchemyLedgerCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.lot_expiry_scanner import (
    SqlAlchemyLotExpiryScanner,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_query import (
    InMemoryQueryLatencyRecorder,
    SqlAlchemyStockQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_settings_repository import (
    SqlAlchemyTenantSettingsRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.infrastructure.workers.lot_expiry_scan import (
    run_lot_expiry_scan_for_tenant,
)
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def _insert_tenant(engine: Engine) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": "T", "slug": f"t-{tenant_id.hex[:8]}"},
        )
    return tenant_id


def _insert_bin(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'S1', 'Site')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :id, :site_id, 'B1', 'Barn')"
            ),
            {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :id, :barn_id, 'P1', 'Pen')"
            ),
            {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'BIN1', 'Bin')"
            ),
            {"tenant_id": tenant_id, "id": bin_id, "pen_id": pen_id},
        )
    return bin_id


def _insert_item(engine: Engine, *, tenant_id: uuid.UUID, code: str = "ITEM-1") -> uuid.UUID:
    item_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (
                    :tenant_id, :id, :code, :name, :item_class, 'ea'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "code": code,
                "name": code,
                "item_class": ITEM_CLASS_SUPPLY,
            },
        )
    return item_id


def _insert_lot_with_balance(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    lot_code: str,
    quantity: Decimal,
    received_at: datetime,
    expiry_date: date | None,
) -> uuid.UUID:
    """Seed a lot with positive on-hand via transfer_in (avoids PO receipt machinery)."""
    lot_id = uuid.uuid4()
    txn_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code,
                    expiry_date, received_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_code,
                    :expiry_date, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_code": lot_code,
                "expiry_date": expiry_date,
                "received_at": received_at,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO input_transaction (
                    tenant_id, id, item_id, bin_id, lot_id, movement_type,
                    quantity, quantity_uom, occurred_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_id, 'transfer_in',
                    :quantity, 'ea', :occurred_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": txn_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_id": lot_id,
                "quantity": quantity,
                "occurred_at": received_at,
            },
        )
    return lot_id


def test_stock_out_without_lot_is_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    INSERT INTO input_transaction (
                        tenant_id, id, item_id, bin_id, lot_id, movement_type,
                        quantity, quantity_uom, occurred_at
                    )
                    VALUES (
                        :tenant_id, :id, :item_id, :bin_id, NULL, 'consumption',
                        -1, 'ea', :occurred_at
                    )
                    """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "bin_id": bin_id,
                "occurred_at": datetime(2026, 9, 11, tzinfo=UTC),
            },
        )


def test_fefo_consume_spans_lots_and_updates_derived_stock(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    early_lot = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="L-EARLY",
        quantity=Decimal("5"),
        received_at=datetime(2026, 1, 10, tzinfo=UTC),
        expiry_date=date(2026, 2, 1),
    )
    late_lot = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="L-LATE",
        quantity=Decimal("5"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=date(2026, 3, 1),
    )

    SessionLocal = sessionmaker(bind=db_engine)
    session: Session = SessionLocal()
    try:
        handler = ConsumeInventoryHandler(
            consumer=SqlAlchemyInventoryConsumer(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uom=UomCompatibilityService(
                catalog=SqlAlchemyUomCatalogRepository(session),
                items=SqlAlchemyCatalogQuery(session),
            ),
            settings=SqlAlchemyTenantSettingsRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        result = handler.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("7"),
                quantity_uom="ea",
                occurred_at=datetime(2026, 9, 11, 15, 0, tzinfo=UTC),
            ),
        )
        assert [leg.lot_id for leg in result.legs] == [early_lot, late_lot]
        assert [leg.quantity for leg in result.legs] == [Decimal("-5"), Decimal("-2")]

        stock_handler = QueryStockHandler(
            stock=SqlAlchemyStockQuery(session),
            latency=InMemoryQueryLatencyRecorder(),
        )
        stock = stock_handler.stock_on_hand(
            tenant_id=tenant_id,
            command=QueryStockOnHandCommand(item_id=item_id, bin_id=bin_id),
        )
        assert stock.quantity == Decimal("3")
        assert stock.duration_ms >= 0

        contents = stock_handler.bin_contents(
            tenant_id=tenant_id,
            command=QueryBinContentsCommand(bin_id=bin_id),
        )
        assert len(contents.lines) == 1
        assert contents.lines[0].quantity == Decimal("3")

        as_of = stock_handler.stock_on_hand(
            tenant_id=tenant_id,
            command=QueryStockOnHandCommand(
                item_id=item_id,
                bin_id=bin_id,
                as_of=datetime(2026, 1, 15, tzinfo=UTC),
            ),
        )
        assert as_of.quantity == Decimal("10")
    finally:
        session.close()


def test_fefo_rejects_insufficient_stock(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="L1",
        quantity=Decimal("2"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=date(2026, 6, 1),
    )

    SessionLocal = sessionmaker(bind=db_engine)
    session: Session = SessionLocal()
    try:
        handler = ConsumeInventoryHandler(
            consumer=SqlAlchemyInventoryConsumer(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uom=UomCompatibilityService(
                catalog=SqlAlchemyUomCatalogRepository(session),
                items=SqlAlchemyCatalogQuery(session),
            ),
            settings=SqlAlchemyTenantSettingsRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        with pytest.raises(InsufficientStockError):
            handler.handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=ConsumeInventoryCommand(
                    item_id=item_id,
                    bin_id=bin_id,
                    quantity=Decimal("5"),
                    quantity_uom="ea",
                    occurred_at=datetime(2026, 9, 11, tzinfo=UTC),
                ),
            )
    finally:
        session.close()


def test_near_expiry_scan_dedupes_and_records_job(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    as_of = date(2026, 9, 10)
    near = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="NEAR",
        quantity=Decimal("1"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=as_of + timedelta(days=3),
    )
    _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="FAR",
        quantity=Decimal("1"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=as_of + timedelta(days=40),
    )

    SessionLocal = sessionmaker(bind=db_engine)
    session: Session = SessionLocal()
    try:
        handler = ScanLotsNearingExpiryHandler(
            scanner=SqlAlchemyLotExpiryScanner(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        first = handler.handle(
            tenant_id=tenant_id,
            command=ScanLotsNearingExpiryCommand(
                as_of=as_of,
                within_days=7,
                started_at=datetime(2026, 9, 10, 8, 0, tzinfo=UTC),
            ),
        )
        assert first.status == "succeeded"
        assert len(first.alerts_emitted) == 1
        assert first.alerts_emitted[0].lot_id == near
        assert first.alerts_skipped_duplicate == 0

        second = handler.handle(
            tenant_id=tenant_id,
            command=ScanLotsNearingExpiryCommand(
                as_of=as_of,
                within_days=7,
                started_at=datetime(2026, 9, 10, 9, 0, tzinfo=UTC),
            ),
        )
        assert second.alerts_emitted == ()
        assert second.alerts_skipped_duplicate == 1

        rows = session.execute(
            text(
                "SELECT COUNT(*) FROM scheduled_job_run WHERE tenant_id = :tenant_id AND job_name = 'lot_expiry_scan'"
            ),
            {"tenant_id": tenant_id},
        ).scalar_one()
        assert rows == 2
    finally:
        session.close()


def test_receipt_requires_cost_and_po_receipt_link(db_engine: Engine) -> None:
    """Receipt CHECK still requires cost + PO receipt id (FR-4.3)."""
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    lot_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, received_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, 'X', :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "received_at": datetime(2026, 1, 1, tzinfo=UTC),
            },
        )
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                    INSERT INTO input_transaction (
                        tenant_id, id, item_id, bin_id, lot_id, movement_type,
                        quantity, quantity_uom, occurred_at
                    )
                    VALUES (
                        :tenant_id, :id, :item_id, :bin_id, :lot_id, 'receipt',
                        1, 'ea', :occurred_at
                    )
                    """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_id": lot_id,
                "occurred_at": datetime(2026, 1, 1, tzinfo=UTC),
            },
        )


def test_linked_correction_reverses_stock(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="L1",
        quantity=Decimal("10"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=date(2026, 6, 1),
    )
    with db_engine.connect() as conn:
        original_id = conn.execute(
            text("SELECT id FROM input_transaction WHERE tenant_id = :tenant_id AND movement_type = 'transfer_in'"),
            {"tenant_id": tenant_id},
        ).scalar_one()

    SessionLocal = sessionmaker(bind=db_engine)
    session: Session = SessionLocal()
    try:
        CorrectLedgerEntryHandler(
            corrector=SqlAlchemyLedgerCorrector(session),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            tenant_id=tenant_id,
            command=CorrectLedgerEntryCommand(
                original_transaction_id=original_id,
                occurred_at=datetime(2026, 9, 11, tzinfo=UTC),
            ),
        )
        stock = QueryStockHandler(
            stock=SqlAlchemyStockQuery(session),
            latency=InMemoryQueryLatencyRecorder(),
        ).stock_on_hand(
            tenant_id=tenant_id,
            command=QueryStockOnHandCommand(item_id=item_id, bin_id=bin_id),
        )
        assert stock.quantity == Decimal("0")
        row = session.execute(
            text(
                """
                SELECT movement_type, quantity, corrects_transaction_id
                FROM input_transaction
                WHERE tenant_id = :tenant_id AND corrects_transaction_id = :original_id
                """
            ),
            {"tenant_id": tenant_id, "original_id": original_id},
        ).one()
        assert row.movement_type == "adjustment"
        assert row.quantity == Decimal("-10")
        assert row.corrects_transaction_id == original_id
    finally:
        session.close()


def test_second_full_reverse_is_domain_conflict(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="L1",
        quantity=Decimal("10"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=date(2026, 6, 1),
    )
    with db_engine.connect() as conn:
        original_id = conn.execute(
            text("SELECT id FROM input_transaction WHERE tenant_id = :tenant_id AND movement_type = 'transfer_in'"),
            {"tenant_id": tenant_id},
        ).scalar_one()

    SessionLocal = sessionmaker(bind=db_engine)
    session: Session = SessionLocal()
    handler = CorrectLedgerEntryHandler(
        corrector=SqlAlchemyLedgerCorrector(session),
        uow=SqlAlchemyUnitOfWork(session),
    )
    command = CorrectLedgerEntryCommand(
        original_transaction_id=original_id,
        occurred_at=datetime(2026, 9, 11, tzinfo=UTC),
    )
    try:
        handler.handle(tenant_id=tenant_id, command=command)
        with pytest.raises(LedgerAlreadyCorrectedError) as raised:
            handler.handle(tenant_id=tenant_id, command=command)
        assert raised.value.error_code == "LEDGER_ALREADY_CORRECTED"
    finally:
        session.close()


def test_fefo_concurrent_consumers_cannot_over_allocate(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="L1",
        quantity=Decimal("10"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=date(2026, 6, 1),
    )

    SessionLocal = sessionmaker(bind=db_engine)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        session = SessionLocal()
        try:
            handler = ConsumeInventoryHandler(
                consumer=SqlAlchemyInventoryConsumer(session),
                authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
                uom=UomCompatibilityService(
                    catalog=SqlAlchemyUomCatalogRepository(session),
                    items=SqlAlchemyCatalogQuery(session),
                ),
                settings=SqlAlchemyTenantSettingsRepository(session),
                uow=SqlAlchemyUnitOfWork(session),
            )
            barrier.wait(timeout=10)
            try:
                handler.handle(
                    context=auth_context_for(tenant_id=tenant_id),
                    command=ConsumeInventoryCommand(
                        item_id=item_id,
                        bin_id=bin_id,
                        quantity=Decimal("10"),
                        quantity_uom="ea",
                        occurred_at=datetime(2026, 9, 11, tzinfo=UTC),
                    ),
                )
                with lock:
                    outcomes.append("ok")
            except InsufficientStockError:
                with lock:
                    outcomes.append("insufficient")
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(outcomes) == ["insufficient", "ok"]
    with db_engine.connect() as conn:
        remaining = conn.execute(
            text(
                "SELECT COALESCE(SUM(quantity), 0) FROM input_transaction "
                "WHERE tenant_id = :tenant_id AND item_id = :item_id AND bin_id = :bin_id"
            ),
            {"tenant_id": tenant_id, "item_id": item_id, "bin_id": bin_id},
        ).scalar_one()
    assert Decimal(str(remaining)) == Decimal("0")


def test_near_expiry_skips_zero_stock_and_records_failure(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    as_of = date(2026, 9, 10)
    depleted_lot = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="EMPTY",
        quantity=Decimal("1"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=as_of + timedelta(days=2),
    )
    # Fully consume so on-hand is zero — lot must not alert.
    SessionLocal = sessionmaker(bind=db_engine)
    session: Session = SessionLocal()
    try:
        ConsumeInventoryHandler(
            consumer=SqlAlchemyInventoryConsumer(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uom=UomCompatibilityService(
                catalog=SqlAlchemyUomCatalogRepository(session),
                items=SqlAlchemyCatalogQuery(session),
            ),
            settings=SqlAlchemyTenantSettingsRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("1"),
                quantity_uom="ea",
                occurred_at=datetime(2026, 9, 10, tzinfo=UTC),
            ),
        )
        result = ScanLotsNearingExpiryHandler(
            scanner=SqlAlchemyLotExpiryScanner(session),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            tenant_id=tenant_id,
            command=ScanLotsNearingExpiryCommand(
                as_of=as_of,
                within_days=7,
                started_at=datetime(2026, 9, 10, 8, 0, tzinfo=UTC),
            ),
        )
        assert result.alerts_emitted == ()
        assert depleted_lot  # retained for clarity
    finally:
        session.close()

    class BoomScanner(SqlAlchemyLotExpiryScanner):
        def scan(self, *, tenant_id: uuid.UUID, request):  # type: ignore[no-untyped-def]
            raise RuntimeError("scan exploded")

    fail_session = SessionLocal()
    try:
        with pytest.raises(RuntimeError, match="scan exploded"):
            ScanLotsNearingExpiryHandler(
                scanner=BoomScanner(fail_session),
                uow=SqlAlchemyUnitOfWork(fail_session),
            ).handle(
                tenant_id=tenant_id,
                command=ScanLotsNearingExpiryCommand(
                    as_of=as_of,
                    within_days=7,
                    started_at=datetime(2026, 9, 10, 10, 0, tzinfo=UTC),
                ),
            )
        status = fail_session.execute(
            text(
                "SELECT status, error_message FROM scheduled_job_run WHERE tenant_id = :tenant_id AND status = 'failed'"
            ),
            {"tenant_id": tenant_id},
        ).one()
        assert status.status == "failed"
        assert "scan exploded" in status.error_message
    finally:
        fail_session.close()


def test_worker_entrypoint_scans_tenant(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    as_of = date(2026, 9, 10)
    _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="NEAR",
        quantity=Decimal("2"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=as_of + timedelta(days=1),
    )
    SessionLocal = sessionmaker(bind=db_engine)
    session = SessionLocal()
    try:
        outcome = run_lot_expiry_scan_for_tenant(
            session=session,
            tenant_id=tenant_id,
            as_of=as_of,
            within_days=7,
        )
        assert outcome.status == "succeeded"
        assert outcome.alerts_emitted == 1
    finally:
        session.close()


def _set_compliance(engine: Engine, tenant_id: uuid.UUID, enabled: bool) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE tenant SET compliance_module_enabled = :enabled WHERE id = :id"),
            {"enabled": enabled, "id": tenant_id},
        )


def _set_expiry_setting(engine: Engine, tenant_id: uuid.UUID, key: str, value: object) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO configuration_override "
                "(tenant_id, id, setting_key, scope_kind, scope_value, value) "
                "VALUES (:t, :i, :k, 'tenant', 'tenant', CAST(:v AS jsonb))"
            ),
            {"t": tenant_id, "i": uuid.uuid4(), "k": key, "v": json.dumps(value)},
        )


def _windows(engine: Engine, tenant_id: uuid.UUID) -> set[int]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT within_days FROM lot_expiry_alert WHERE tenant_id = :t"),
            {"t": tenant_id},
        ).scalars()
        return set(rows)


def test_each_tenant_scan_uses_its_own_horizon_and_flag_off_stays_at_30(db_engine: Engine) -> None:
    as_of = date(2026, 9, 10)
    wide, narrow, off = (_insert_tenant(db_engine) for _ in range(3))
    _set_compliance(db_engine, off, False)
    _set_expiry_setting(db_engine, wide, "expiry_scan_within_days", 60)
    _set_expiry_setting(db_engine, narrow, "expiry_scan_within_days", 15)
    _set_expiry_setting(db_engine, off, "expiry_scan_within_days", 90)
    for tenant_id in (wide, narrow, off):
        bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
        item_id = _insert_item(db_engine, tenant_id=tenant_id, code=f"ITEM-{tenant_id.hex[:6]}")
        for code, days in (("SOON", 10), ("MID", 45)):
            _insert_lot_with_balance(
                db_engine,
                tenant_id=tenant_id,
                item_id=item_id,
                bin_id=bin_id,
                lot_code=code,
                quantity=Decimal("1"),
                received_at=datetime(2026, 1, 1, tzinfo=UTC),
                expiry_date=as_of + timedelta(days=days),
            )

    def scan(tenant_id: uuid.UUID) -> int:
        session = sessionmaker(bind=db_engine)()
        try:
            outcome = run_lot_expiry_scan_for_tenant(session=session, tenant_id=tenant_id, as_of=as_of)
            assert outcome.status == "succeeded"
            return outcome.alerts_emitted
        finally:
            session.close()

    assert scan(wide) == 2
    assert scan(narrow) == 1
    assert scan(off) == 1
    assert _windows(db_engine, wide) == {60}
    assert _windows(db_engine, narrow) == {15}
    assert _windows(db_engine, off) == {30}


def test_a_wider_horizon_keeps_the_earlier_alert(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    as_of = date(2026, 9, 10)
    _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        lot_code="NEAR",
        quantity=Decimal("1"),
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        expiry_date=as_of + timedelta(days=5),
    )
    SessionLocal = sessionmaker(bind=db_engine)
    for window in (30, 60):
        session = SessionLocal()
        try:
            outcome = run_lot_expiry_scan_for_tenant(
                session=session,
                tenant_id=tenant_id,
                as_of=as_of,
                within_days=window,
                include_feed=True,
            )
            assert outcome.status == "succeeded"
            assert outcome.alerts_emitted == 1
        finally:
            session.close()
    assert _windows(db_engine, tenant_id) == {30, 60}


def test_dated_feed_is_scanned_only_when_included(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    supply_id = _insert_item(db_engine, tenant_id=tenant_id, code="SUP")
    feed_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom) "
                "VALUES (:t, :i, 'FEED', 'Feed', :c, 'kg')"
            ),
            {"t": tenant_id, "i": feed_id, "c": ITEM_CLASS_FEED_INGREDIENT},
        )
        conn.execute(
            text("INSERT INTO feed_ingredient (tenant_id, id, item_class) VALUES (:t, :i, :c)"),
            {"t": tenant_id, "i": feed_id, "c": ITEM_CLASS_FEED_INGREDIENT},
        )
    as_of = date(2026, 9, 10)
    for item_id, code in ((supply_id, "SUP-LOT"), (feed_id, "FEED-LOT")):
        _insert_lot_with_balance(
            db_engine,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=bin_id,
            lot_code=code,
            quantity=Decimal("1"),
            received_at=datetime(2026, 1, 1, tzinfo=UTC),
            expiry_date=as_of + timedelta(days=5),
        )
    session = sessionmaker(bind=db_engine)()
    try:
        first = run_lot_expiry_scan_for_tenant(session=session, tenant_id=tenant_id, as_of=as_of)
        assert first.alerts_emitted == 1
    finally:
        session.close()
    _set_expiry_setting(db_engine, tenant_id, "expiry_include_feed", True)
    session = sessionmaker(bind=db_engine)()
    try:
        second = run_lot_expiry_scan_for_tenant(session=session, tenant_id=tenant_id, as_of=as_of)
        assert second.alerts_emitted == 1
    finally:
        session.close()
    with db_engine.connect() as conn:
        codes = set(
            conn.execute(
                text(
                    "SELECT lot.lot_code FROM lot_expiry_alert alert "
                    "JOIN inventory_lot lot ON lot.tenant_id = alert.tenant_id AND lot.id = alert.lot_id "
                    "WHERE alert.tenant_id = :t"
                ),
                {"t": tenant_id},
            ).scalars()
        )
    assert codes == {"SUP-LOT", "FEED-LOT"}
