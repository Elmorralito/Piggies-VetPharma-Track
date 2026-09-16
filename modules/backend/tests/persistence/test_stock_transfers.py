"""FR-5.1 / FR-5.2 / FR-5.3 — paired stock transfers with atomic complete/cancel."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.stock_transfer import (
    TransferQuantity,
    TransferRoute,
)
from piggies_vetpharma_track.application.use_cases.cancel_stock_transfer import (
    CancelStockTransferCommand,
    CancelStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.complete_stock_transfer import (
    CompleteStockTransferCommand,
    CompleteStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.initiate_stock_transfer import (
    InitiateStockTransferCommand,
    InitiateStockTransferHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.transfers import (
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_INITIATED,
    TransferStateConflictError,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_transfer import (
    SqlAlchemyStockTransferWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def _insert_tenant(engine: Engine) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": "Xfer", "slug": f"xfer-{tenant_id.hex[:8]}"},
        )
    return tenant_id


def _insert_two_bins(engine: Engine, *, tenant_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    source_bin_id = uuid.uuid4()
    dest_bin_id = uuid.uuid4()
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
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'SRC', 'Source')"
            ),
            {"tenant_id": tenant_id, "id": source_bin_id, "pen_id": pen_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'DST', 'Dest')"
            ),
            {"tenant_id": tenant_id, "id": dest_bin_id, "pen_id": pen_id},
        )
    return source_bin_id, dest_bin_id


def _insert_item(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
    item_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (
                    :tenant_id, :id, 'ITEM-X', 'Item X', :item_class, 'ea'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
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
    quantity: Decimal,
) -> uuid.UUID:
    lot_id = uuid.uuid4()
    txn_id = uuid.uuid4()
    received_at = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code,
                    expiry_date, received_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, 'LOT-X',
                    :expiry_date, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "expiry_date": date(2027, 1, 1),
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


def _handlers(session):  # type: ignore[no-untyped-def]
    writer = SqlAlchemyStockTransferWriter(session)
    authorizer = PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session))
    uow = SqlAlchemyUnitOfWork(session)
    return (
        InitiateStockTransferHandler(writer=writer, authorizer=authorizer, uow=uow),
        CompleteStockTransferHandler(writer=writer, authorizer=authorizer, uow=uow),
        CancelStockTransferHandler(writer=writer, authorizer=authorizer, uow=uow),
    )


def test_complete_writes_exactly_two_paired_legs(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    source_bin_id, dest_bin_id = _insert_two_bins(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    qty = Decimal("40.000000")
    lot_id = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=source_bin_id,
        quantity=qty,
    )

    session_factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        initiate, complete, _cancel = _handlers(session)
        initiated = initiate.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=InitiateStockTransferCommand(
                route=TransferRoute(
                    item_id=item_id,
                    lot_id=lot_id,
                    source_bin_id=source_bin_id,
                    destination_bin_id=dest_bin_id,
                    amount=TransferQuantity(quantity=qty, quantity_uom="ea"),
                ),
                initiated_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
            ),
        )
        assert initiated.status == STATUS_INITIATED
        assert initiated.legs.outbound_transaction_id is None

        completed = complete.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=CompleteStockTransferCommand(
                transfer_id=initiated.transfer_id,
                completed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    assert completed.status == STATUS_COMPLETED
    assert completed.legs.outbound_transaction_id is not None
    assert completed.legs.inbound_transaction_id is not None
    assert completed.legs.outbound_transaction_id != completed.legs.inbound_transaction_id

    with db_engine.connect() as conn:
        legs = (
            conn.execute(
                text(
                    """
                SELECT movement_type, quantity, bin_id, lot_id
                FROM input_transaction
                WHERE tenant_id = :t AND id IN (:out_id, :in_id)
                ORDER BY movement_type
                """
                ),
                {
                    "t": tenant_id,
                    "out_id": completed.legs.outbound_transaction_id,
                    "in_id": completed.legs.inbound_transaction_id,
                },
            )
            .mappings()
            .all()
        )
        lot_bin = conn.execute(
            text("SELECT bin_id FROM inventory_lot WHERE tenant_id = :t AND id = :lot"),
            {"t": tenant_id, "lot": lot_id},
        ).scalar_one()

    assert len(legs) == 2
    by_type = {row["movement_type"]: row for row in legs}
    assert by_type["transfer_in"]["quantity"] == qty
    assert by_type["transfer_out"]["quantity"] == -qty
    assert by_type["transfer_out"]["bin_id"] == source_bin_id
    assert by_type["transfer_in"]["bin_id"] == dest_bin_id
    assert by_type["transfer_in"]["lot_id"] == lot_id
    assert lot_bin == dest_bin_id


def test_fault_after_outbound_leg_rolls_back(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    source_bin_id, dest_bin_id = _insert_two_bins(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    qty = Decimal("10.000000")
    lot_id = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=source_bin_id,
        quantity=qty,
    )

    session_factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        initiate, _complete, _cancel = _handlers(session)
        initiated = initiate.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=InitiateStockTransferCommand(
                route=TransferRoute(
                    item_id=item_id,
                    lot_id=lot_id,
                    source_bin_id=source_bin_id,
                    destination_bin_id=dest_bin_id,
                    amount=TransferQuantity(quantity=qty, quantity_uom="ea"),
                ),
                initiated_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    class _FaultyWriter(SqlAlchemyStockTransferWriter):
        def complete(self, *, tenant_id: uuid.UUID, request):  # type: ignore[no-untyped-def]
            from piggies_vetpharma_track.domain.ledger import MOVEMENT_TYPE_TRANSFER_OUT
            from piggies_vetpharma_track.infrastructure.persistence.models.ledger import (
                InputTransaction,
            )
            from piggies_vetpharma_track.infrastructure.persistence.models.transfers import (
                StockTransfer,
            )

            transfer = self._session.get(StockTransfer, (tenant_id, request.transfer_id))
            assert transfer is not None
            outbound = InputTransaction(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                item_id=transfer.item_id,
                bin_id=transfer.source_bin_id,
                lot_id=transfer.lot_id,
                movement_type=MOVEMENT_TYPE_TRANSFER_OUT,
                quantity=-transfer.quantity,
                quantity_uom=transfer.quantity_uom,
                occurred_at=request.completed_at,
            )
            self._session.add(outbound)
            self._session.flush()
            raise RuntimeError("injected failure after outbound leg")

    session = session_factory()
    try:
        handler = CompleteStockTransferHandler(
            writer=_FaultyWriter(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uow=SqlAlchemyUnitOfWork(session),
        )
        with pytest.raises(RuntimeError, match="injected failure"):
            handler.handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=CompleteStockTransferCommand(
                    transfer_id=initiated.transfer_id,
                    completed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
                ),
            )
    finally:
        session.close()

    with db_engine.connect() as conn:
        status = conn.execute(
            text("SELECT status FROM stock_transfer WHERE tenant_id = :t AND id = :id"),
            {"t": tenant_id, "id": initiated.transfer_id},
        ).scalar_one()
        transfer_legs = conn.execute(
            text(
                """
                SELECT count(*) FROM input_transaction
                WHERE tenant_id = :t AND movement_type = 'transfer_out'
                """
            ),
            {"t": tenant_id},
        ).scalar_one()
        out_count = transfer_legs
        in_count = conn.execute(
            text(
                """
                SELECT count(*) FROM input_transaction
                WHERE tenant_id = :t AND movement_type = 'transfer_in'
                """
            ),
            {"t": tenant_id},
        ).scalar_one()

    assert status == STATUS_INITIATED
    assert out_count == 0
    assert in_count == 1  # seed only


def test_cancel_only_from_initiated_and_is_idempotent(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    source_bin_id, dest_bin_id = _insert_two_bins(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    qty = Decimal("5.000000")
    lot_id = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=source_bin_id,
        quantity=qty,
    )

    session_factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        initiate, complete, cancel = _handlers(session)
        initiated = initiate.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=InitiateStockTransferCommand(
                route=TransferRoute(
                    item_id=item_id,
                    lot_id=lot_id,
                    source_bin_id=source_bin_id,
                    destination_bin_id=dest_bin_id,
                    amount=TransferQuantity(quantity=qty, quantity_uom="ea"),
                ),
                initiated_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
            ),
        )
        cancelled = cancel.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=CancelStockTransferCommand(
                transfer_id=initiated.transfer_id,
                cancelled_at=datetime(2026, 9, 11, 10, 30, tzinfo=UTC),
            ),
        )
        replay = cancel.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=CancelStockTransferCommand(
                transfer_id=initiated.transfer_id,
                cancelled_at=datetime(2026, 9, 11, 10, 45, tzinfo=UTC),
            ),
        )
        assert cancelled.status == STATUS_CANCELLED
        assert replay.status == STATUS_CANCELLED
        assert replay.times.cancelled_at == cancelled.times.cancelled_at

        other = initiate.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=InitiateStockTransferCommand(
                route=TransferRoute(
                    item_id=item_id,
                    lot_id=lot_id,
                    source_bin_id=source_bin_id,
                    destination_bin_id=dest_bin_id,
                    amount=TransferQuantity(quantity=qty, quantity_uom="ea"),
                ),
                initiated_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
            ),
        )
        complete.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=CompleteStockTransferCommand(
                transfer_id=other.transfer_id,
                completed_at=datetime(2026, 9, 11, 12, 30, tzinfo=UTC),
            ),
        )
        with pytest.raises(TransferStateConflictError):
            cancel.handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=CancelStockTransferCommand(
                    transfer_id=other.transfer_id,
                    cancelled_at=datetime(2026, 9, 11, 13, 0, tzinfo=UTC),
                ),
            )
    finally:
        session.close()


def test_complete_is_idempotent(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    source_bin_id, dest_bin_id = _insert_two_bins(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    qty = Decimal("7.000000")
    lot_id = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=source_bin_id,
        quantity=qty,
    )

    session_factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        initiate, complete, _cancel = _handlers(session)
        initiated = initiate.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=InitiateStockTransferCommand(
                route=TransferRoute(
                    item_id=item_id,
                    lot_id=lot_id,
                    source_bin_id=source_bin_id,
                    destination_bin_id=dest_bin_id,
                    amount=TransferQuantity(quantity=qty, quantity_uom="ea"),
                ),
                initiated_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
            ),
        )
        first = complete.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=CompleteStockTransferCommand(
                transfer_id=initiated.transfer_id,
                completed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
            ),
        )
        second = complete.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=CompleteStockTransferCommand(
                transfer_id=initiated.transfer_id,
                completed_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    assert first.status == STATUS_COMPLETED
    assert second.legs.outbound_transaction_id == first.legs.outbound_transaction_id
    assert second.legs.inbound_transaction_id == first.legs.inbound_transaction_id

    with db_engine.connect() as conn:
        out_count = conn.execute(
            text(
                """
                SELECT count(*) FROM input_transaction
                WHERE tenant_id = :t AND movement_type = 'transfer_out'
                """
            ),
            {"t": tenant_id},
        ).scalar_one()
    assert out_count == 1


def test_completed_without_legs_rejected_by_check(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    source_bin_id, dest_bin_id = _insert_two_bins(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    lot_id = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=source_bin_id,
        quantity=Decimal("1"),
    )
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO stock_transfer (
                    tenant_id, id, status, item_id, lot_id,
                    source_bin_id, destination_bin_id, quantity, quantity_uom,
                    initiated_at, completed_at
                )
                VALUES (
                    :tenant_id, :id, 'completed', :item_id, :lot_id,
                    :source_bin_id, :destination_bin_id, 1, 'ea',
                    :initiated_at, :completed_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "lot_id": lot_id,
                "source_bin_id": source_bin_id,
                "destination_bin_id": dest_bin_id,
                "initiated_at": datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
                "completed_at": datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
            },
        )


def test_completed_with_mismatched_leg_quantity_rejected_by_trigger(
    db_engine: Engine,
) -> None:
    """Deferred trigger must reject completed headers whose legs do not pair."""
    tenant_id = _insert_tenant(db_engine)
    source_bin_id, dest_bin_id = _insert_two_bins(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    lot_id = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=source_bin_id,
        quantity=Decimal("10"),
    )
    outbound_id = uuid.uuid4()
    inbound_id = uuid.uuid4()
    transfer_id = uuid.uuid4()
    occurred = datetime(2026, 9, 11, 11, 0, tzinfo=UTC)

    with pytest.raises(Exception, match="transfer legs must equal transfer quantity"), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO input_transaction (
                    tenant_id, id, item_id, bin_id, lot_id, movement_type,
                    quantity, quantity_uom, occurred_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_id, 'transfer_out',
                    -10, 'ea', :occurred_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": outbound_id,
                "item_id": item_id,
                "bin_id": source_bin_id,
                "lot_id": lot_id,
                "occurred_at": occurred,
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
                    5, 'ea', :occurred_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": inbound_id,
                "item_id": item_id,
                "bin_id": dest_bin_id,
                "lot_id": lot_id,
                "occurred_at": occurred,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO stock_transfer (
                    tenant_id, id, status, item_id, lot_id,
                    source_bin_id, destination_bin_id, quantity, quantity_uom,
                    outbound_transaction_id, inbound_transaction_id,
                    initiated_at, completed_at
                )
                VALUES (
                    :tenant_id, :id, 'completed', :item_id, :lot_id,
                    :source_bin_id, :destination_bin_id, 10, 'ea',
                    :outbound_id, :inbound_id,
                    :initiated_at, :completed_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": transfer_id,
                "item_id": item_id,
                "lot_id": lot_id,
                "source_bin_id": source_bin_id,
                "destination_bin_id": dest_bin_id,
                "outbound_id": outbound_id,
                "inbound_id": inbound_id,
                "initiated_at": datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
                "completed_at": occurred,
            },
        )


def test_concurrent_complete_never_creates_two_pairs(db_engine: Engine) -> None:
    """Two concurrent completes must yield one pair of legs (idempotent replay)."""
    tenant_id = _insert_tenant(db_engine)
    source_bin_id, dest_bin_id = _insert_two_bins(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    qty = Decimal("12.000000")
    lot_id = _insert_lot_with_balance(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=source_bin_id,
        quantity=qty,
    )

    session_factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        initiate, _complete, _cancel = _handlers(session)
        initiated = initiate.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=InitiateStockTransferCommand(
                route=TransferRoute(
                    item_id=item_id,
                    lot_id=lot_id,
                    source_bin_id=source_bin_id,
                    destination_bin_id=dest_bin_id,
                    amount=TransferQuantity(quantity=qty, quantity_uom="ea"),
                ),
                initiated_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()
    leg_ids: list[tuple[uuid.UUID | None, uuid.UUID | None]] = []

    def worker() -> None:
        worker_session = session_factory()
        try:
            _, complete, _ = _handlers(worker_session)
            barrier.wait(timeout=10)
            result = complete.handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=CompleteStockTransferCommand(
                    transfer_id=initiated.transfer_id,
                    completed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
                ),
            )
            with lock:
                outcomes.append(result.status)
                leg_ids.append(
                    (result.legs.outbound_transaction_id, result.legs.inbound_transaction_id),
                )
        except Exception as exc:  # noqa: BLE001 — collect race outcomes
            with lock:
                outcomes.append(type(exc).__name__)
        finally:
            worker_session.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert outcomes.count(STATUS_COMPLETED) == 2
    assert len({pair for pair in leg_ids}) == 1

    with db_engine.connect() as conn:
        out_count = conn.execute(
            text(
                """
                SELECT count(*) FROM input_transaction
                WHERE tenant_id = :t AND movement_type = 'transfer_out'
                """
            ),
            {"t": tenant_id},
        ).scalar_one()
        in_count = conn.execute(
            text(
                """
                SELECT count(*) FROM input_transaction
                WHERE tenant_id = :t AND movement_type = 'transfer_in'
                """
            ),
            {"t": tenant_id},
        ).scalar_one()
        status = conn.execute(
            text("SELECT status FROM stock_transfer WHERE tenant_id = :t AND id = :id"),
            {"t": tenant_id, "id": initiated.transfer_id},
        ).scalar_one()

    assert out_count == 1
    assert in_count == 2  # seed balance + one inbound leg
    assert status == STATUS_COMPLETED
