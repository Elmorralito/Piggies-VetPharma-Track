"""FR-6.1 / FR-6.2 / FR-6.3 / FR-6.4 — physical counts, close lock, audited adjustments."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.use_cases.adjust_inventory_count_line import (
    AdjustInventoryCountLineCommand,
    AdjustInventoryCountLineHandler,
)
from piggies_vetpharma_track.application.use_cases.close_inventory_count import (
    CloseInventoryCountCommand,
    CloseInventoryCountHandler,
)
from piggies_vetpharma_track.application.use_cases.open_inventory_count import (
    OpenInventoryCountCommand,
    OpenInventoryCountHandler,
)
from piggies_vetpharma_track.application.use_cases.upsert_inventory_count_line import (
    UpsertInventoryCountLineCommand,
    UpsertInventoryCountLineHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.counts import (
    STATUS_CLOSED,
    STATUS_OPEN,
    CountLineAlreadyAdjustedError,
    CountStateConflictError,
    ZeroVarianceAdjustmentError,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_count import (
    SqlAlchemyInventoryCountWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def _insert_tenant(engine: Engine) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": "Counts", "slug": f"counts-{tenant_id.hex[:8]}"},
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
                    :tenant_id, :id, 'ITEM-C', 'Item C', :item_class, 'ea'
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


def _insert_user(engine: Engine, *, tenant_id: uuid.UUID, email: str) -> uuid.UUID:
    user_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app_user (tenant_id, id, email, display_name, password_hash)
                VALUES (:tenant_id, :id, :email, :name, 'hash')
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "name": email,
            },
        )
    return user_id


def _seed_stock(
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
                    :tenant_id, :id, :item_id, :bin_id, 'LOT-C',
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
                    tenant_id, id, item_id, bin_id, lot_id,
                    movement_type, quantity, quantity_uom, occurred_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_id,
                    'transfer_in', :quantity, 'ea', :occurred_at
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
    return txn_id


def _handlers(
    engine: Engine,
) -> tuple[
    OpenInventoryCountHandler,
    UpsertInventoryCountLineHandler,
    CloseInventoryCountHandler,
    AdjustInventoryCountLineHandler,
    sessionmaker,
]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    writer = SqlAlchemyInventoryCountWriter(session)
    uow = SqlAlchemyUnitOfWork(session)
    authorizer = PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session))
    return (
        OpenInventoryCountHandler(writer=writer, authorizer=authorizer, uow=uow),
        UpsertInventoryCountLineHandler(writer=writer, authorizer=authorizer, uow=uow),
        CloseInventoryCountHandler(writer=writer, authorizer=authorizer, uow=uow),
        AdjustInventoryCountLineHandler(writer=writer, authorizer=authorizer, uow=uow),
        factory,
    )


def test_open_upsert_close_snapshots_expected_and_derives_variance(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _seed_stock(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("10"),
    )
    open_h, upsert_h, close_h, _, factory = _handlers(db_engine)
    session = factory()

    opened = open_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=OpenInventoryCountCommand(
            bin_id=bin_id,
            opened_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
        ),
    )
    assert opened.status == STATUS_OPEN
    assert opened.lines == ()

    with_line = upsert_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=UpsertInventoryCountLineCommand(
            count_id=opened.count_id,
            item_id=item_id,
            counted_qty=Decimal("8"),
            quantity_uom="ea",
        ),
    )
    assert len(with_line.lines) == 1
    assert with_line.lines[0].expected_qty is None
    assert with_line.lines[0].variance is None

    closed = close_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=CloseInventoryCountCommand(
            count_id=opened.count_id,
            closed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
        ),
    )
    assert closed.status == STATUS_CLOSED
    assert closed.lines[0].expected_qty == Decimal("10")
    assert closed.lines[0].variance == Decimal("-2")

    row = session.execute(
        text(
            """
            SELECT expected_qty, counted_qty
            FROM inventory_count_line
            WHERE tenant_id = :tenant_id AND count_id = :count_id
            """
        ),
        {"tenant_id": tenant_id, "count_id": opened.count_id},
    ).one()
    assert row.expected_qty == Decimal("10")
    assert row.counted_qty == Decimal("8")
    session.close()


def test_second_close_and_line_edit_after_close_conflict(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _seed_stock(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("5"),
    )
    open_h, upsert_h, close_h, _, _ = _handlers(db_engine)

    opened = open_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=OpenInventoryCountCommand(
            bin_id=bin_id,
            opened_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
        ),
    )
    upsert_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=UpsertInventoryCountLineCommand(
            count_id=opened.count_id,
            item_id=item_id,
            counted_qty=Decimal("5"),
            quantity_uom="ea",
        ),
    )
    close_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=CloseInventoryCountCommand(
            count_id=opened.count_id,
            closed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
        ),
    )

    with pytest.raises(CountStateConflictError):
        close_h.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=CloseInventoryCountCommand(
                count_id=opened.count_id,
                closed_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
            ),
        )

    with pytest.raises(CountStateConflictError):
        upsert_h.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=UpsertInventoryCountLineCommand(
                count_id=opened.count_id,
                item_id=item_id,
                counted_qty=Decimal("4"),
                quantity_uom="ea",
            ),
        )


def test_zero_variance_adjustment_writes_no_ledger_row(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    actor_id = _insert_user(db_engine, tenant_id=tenant_id, email="actor@ex.com")
    approver_id = _insert_user(db_engine, tenant_id=tenant_id, email="approver@ex.com")
    _seed_stock(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("10"),
    )
    open_h, upsert_h, close_h, adjust_h, factory = _handlers(db_engine)
    session = factory()

    opened = open_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=OpenInventoryCountCommand(
            bin_id=bin_id,
            opened_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
            actor_user_id=actor_id,
        ),
    )
    with_line = upsert_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=UpsertInventoryCountLineCommand(
            count_id=opened.count_id,
            item_id=item_id,
            counted_qty=Decimal("10"),
            quantity_uom="ea",
        ),
    )
    close_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=CloseInventoryCountCommand(
            count_id=opened.count_id,
            closed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
            closed_by_user_id=actor_id,
        ),
    )

    before = session.execute(
        text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
        {"tenant_id": tenant_id},
    ).scalar_one()

    with pytest.raises(ZeroVarianceAdjustmentError):
        adjust_h.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=AdjustInventoryCountLineCommand(
                count_id=opened.count_id,
                line_id=with_line.lines[0].line_id,
                reason_code="NOOP",
                approved_by_user_id=approver_id,
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
            ),
        )

    after = session.execute(
        text("SELECT count(*) FROM input_transaction WHERE tenant_id = :tenant_id"),
        {"tenant_id": tenant_id},
    ).scalar_one()
    assert after == before
    session.close()


def test_adjustment_persists_audit_fields_and_is_idempotent_per_line(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    actor_id = _insert_user(db_engine, tenant_id=tenant_id, email="actor2@ex.com")
    approver_id = _insert_user(db_engine, tenant_id=tenant_id, email="approver2@ex.com")
    seed_txn = _seed_stock(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("10"),
    )
    open_h, upsert_h, close_h, adjust_h, factory = _handlers(db_engine)
    session = factory()

    opened = open_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=OpenInventoryCountCommand(
            bin_id=bin_id,
            opened_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
            actor_user_id=actor_id,
        ),
    )
    with_line = upsert_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=UpsertInventoryCountLineCommand(
            count_id=opened.count_id,
            item_id=item_id,
            counted_qty=Decimal("7"),
            quantity_uom="ea",
        ),
    )
    close_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=CloseInventoryCountCommand(
            count_id=opened.count_id,
            closed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
            closed_by_user_id=actor_id,
        ),
    )

    result = adjust_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=AdjustInventoryCountLineCommand(
            count_id=opened.count_id,
            line_id=with_line.lines[0].line_id,
            reason_code="SHRINK",
            approved_by_user_id=approver_id,
            actor_user_id=actor_id,
            occurred_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
            corrects_transaction_id=seed_txn,
        ),
    )
    assert result.variance == Decimal("-3")

    row = session.execute(
        text(
            """
            SELECT movement_type, quantity, reason_code, approved_by_user_id,
                   actor_user_id, source_count_line_id, corrects_transaction_id, lot_id
            FROM input_transaction
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": result.transaction_id},
    ).one()
    assert row.movement_type == "adjustment"
    assert row.quantity == Decimal("-3")
    assert row.reason_code == "SHRINK"
    assert row.approved_by_user_id == approver_id
    assert row.actor_user_id == actor_id
    assert row.source_count_line_id == with_line.lines[0].line_id
    assert row.corrects_transaction_id == seed_txn
    assert row.lot_id is not None

    with pytest.raises(CountLineAlreadyAdjustedError):
        adjust_h.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=AdjustInventoryCountLineCommand(
                count_id=opened.count_id,
                line_id=with_line.lines[0].line_id,
                reason_code="SHRINK",
                approved_by_user_id=approver_id,
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 9, 11, 13, 0, tzinfo=UTC),
            ),
        )
    session.close()


def test_closed_count_and_expected_qty_are_structurally_immutable(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    bin_id = _insert_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _seed_stock(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("10"),
    )
    open_h, upsert_h, close_h, _, _ = _handlers(db_engine)

    opened = open_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=OpenInventoryCountCommand(
            bin_id=bin_id,
            opened_at=datetime(2026, 9, 11, 10, 0, tzinfo=UTC),
        ),
    )
    with_line = upsert_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=UpsertInventoryCountLineCommand(
            count_id=opened.count_id,
            item_id=item_id,
            counted_qty=Decimal("9"),
            quantity_uom="ea",
        ),
    )
    close_h.handle(
        context=auth_context_for(tenant_id=tenant_id),
        command=CloseInventoryCountCommand(
            count_id=opened.count_id,
            closed_at=datetime(2026, 9, 11, 11, 0, tzinfo=UTC),
        ),
    )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE inventory_count
                SET status = 'open', closed_at = NULL
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": opened.count_id},
        )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE inventory_count_line
                SET counted_qty = 1
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": with_line.lines[0].line_id},
        )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE inventory_count_line
                SET expected_qty = 99
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": with_line.lines[0].line_id},
        )

    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_count_line (
                    tenant_id, id, count_id, item_id, counted_qty, quantity_uom
                )
                VALUES (
                    :tenant_id, :id, :count_id, :item_id, 1, 'ea'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "count_id": opened.count_id,
                "item_id": item_id,
            },
        )
