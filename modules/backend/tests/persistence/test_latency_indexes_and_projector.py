"""Indexes, FEFO scale latency, and projector lag (NFR-2.1 / NFR-2.2 / NFR-6.2)."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.inventory_consumer import ConsumeInventoryRequest
from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.application.ports.stock_query import StockOnHandQuery
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_consumer import (
    SqlAlchemyInventoryConsumer,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import (
    SqlAlchemyOutboxWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_query import (
    SqlAlchemyStockQuery,
)
from piggies_vetpharma_track.infrastructure.workers.stock_projector import (
    outbox_lag_seconds,
    run_stock_projector_for_tenant,
)


def _seed_bin_world(engine: Engine) -> dict[str, uuid.UUID]:
    tenant_id = uuid.uuid4()
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    item_id = uuid.uuid4()
    user_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": "perf", "slug": f"perf-{tenant_id.hex[:8]}"},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'U', 'U', false, 'x')
                """
            ),
            {"tenant_id": tenant_id, "id": user_id, "email": f"{user_id.hex}@ex.com"},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name, timezone) VALUES (:tenant_id, :id, 'S', 'Site', 'UTC')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :id, :site_id, 'B', 'Barn')"
            ),
            {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :id, :barn_id, 'P', 'Pen')"),
            {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'BIN', 'Bin')"),
            {"tenant_id": tenant_id, "id": bin_id, "pen_id": pen_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item
                  (tenant_id, id, code, name, item_class, base_uom, is_active)
                VALUES
                  (:tenant_id, :id, 'SKU', 'Sku', :item_class, 'kg', true)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_SUPPLY,
            },
        )
    return {
        "tenant_id": tenant_id,
        "bin_id": bin_id,
        "item_id": item_id,
        "user_id": user_id,
    }


def test_required_latency_indexes_exist(db_engine: Engine) -> None:
    with db_engine.connect() as conn:
        rows = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT indexname FROM pg_indexes
                    WHERE tablename IN (
                        'input_transaction',
                        'inventory_lot',
                        'outbox_event',
                        'stock_transfer'
                    )
                    """
                )
            )
        }
    assert "ix_input_txn_tenant_item_bin_occurred_at" in rows
    assert "ix_input_txn_tenant_id_lot_id" in rows
    assert "ix_inventory_lot_tenant_item_bin_fefo" in rows
    assert "uq_input_txn_tenant_id_corrects_transaction_id" in rows
    assert "ix_outbox_event_pending_claim" in rows
    assert "uq_stock_transfer_tenant_lot_initiated" in rows
    assert "ix_input_txn_tenant_id_item_id_bin_id" not in rows


def test_stock_on_hand_p95_under_200ms_at_representative_scale(db_engine: Engine) -> None:
    """Representative scale: 10_000 ledger rows for one item/bin (docs/slo.md)."""
    world = _seed_bin_world(db_engine)
    tenant_id = world["tenant_id"]
    item_id = world["item_id"]
    bin_id = world["bin_id"]
    base = datetime(2026, 1, 1, tzinfo=UTC)
    scale = 10_000

    rows = [
        {
            "tenant_id": tenant_id,
            "id": uuid.uuid4(),
            "item_id": item_id,
            "bin_id": bin_id,
            "qty": Decimal("1"),
            "occurred_at": base + timedelta(seconds=i),
        }
        for i in range(scale)
    ]
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO input_transaction
                  (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity,
                   quantity_uom, occurred_at)
                VALUES
                  (:tenant_id, :id, :item_id, :bin_id, NULL, 'adjustment', :qty,
                   'kg', :occurred_at)
                """
            ),
            rows,
        )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    samples: list[float] = []
    with factory() as session:
        query = SqlAlchemyStockQuery(session)
        for _ in range(20):
            result = query.stock_on_hand(
                tenant_id=tenant_id,
                query=StockOnHandQuery(item_id=item_id, bin_id=bin_id),
            )
            samples.append(result.duration_ms)
    samples.sort()
    p95 = samples[max(0, int(0.95 * len(samples)) - 1)]
    assert p95 < 200.0, f"stock_on_hand p95={p95:.2f}ms exceeds 200ms"


def test_fefo_selection_p95_under_100ms_with_500_lots(db_engine: Engine) -> None:
    world = _seed_bin_world(db_engine)
    tenant_id = world["tenant_id"]
    item_id = world["item_id"]
    bin_id = world["bin_id"]
    user_id = world["user_id"]
    received = datetime(2026, 1, 1, tzinfo=UTC)

    with db_engine.begin() as conn:
        for i in range(500):
            lot_id = uuid.uuid4()
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_lot
                      (tenant_id, id, item_id, bin_id, lot_code, expiry_date, received_at)
                    VALUES
                      (:tenant_id, :id, :item_id, :bin_id, :lot_code, :expiry, :received_at)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": lot_id,
                    "item_id": item_id,
                    "bin_id": bin_id,
                    "lot_code": f"L{i:04d}",
                    "expiry": date(2026, 6, 1) + timedelta(days=i % 30),
                    "received_at": received + timedelta(minutes=i),
                },
            )
            conn.execute(
                text(
                    """
                    INSERT INTO input_transaction
                      (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity,
                       quantity_uom, occurred_at)
                    VALUES
                      (:tenant_id, :id, :item_id, :bin_id, :lot_id, 'adjustment', 10,
                       'kg', :occurred_at)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": uuid.uuid4(),
                    "item_id": item_id,
                    "bin_id": bin_id,
                    "lot_id": lot_id,
                    "occurred_at": received,
                },
            )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    samples: list[float] = []
    with factory() as session:
        consumer = SqlAlchemyInventoryConsumer(session)
        for _ in range(10):
            started = time.perf_counter()
            # Lock path only (with_for_update intact) — consume would append rows.
            consumer.lock_lot_availability(
                tenant_id=tenant_id,
                request=ConsumeInventoryRequest(
                    item_id=item_id,
                    bin_id=bin_id,
                    quantity=Decimal("1"),
                    quantity_uom="kg",
                    occurred_at=datetime.now(tz=UTC),
                    actor_user_id=user_id,
                ),
            )
            session.rollback()
            samples.append((time.perf_counter() - started) * 1000.0)
    samples.sort()
    p95 = samples[max(0, int(0.95 * len(samples)) - 1)]
    assert p95 < 100.0, f"FEFO selection p95={p95:.2f}ms exceeds 100ms"


def test_stock_projector_lags_independently_of_writes(db_engine: Engine) -> None:
    world = _seed_bin_world(db_engine)
    tenant_id = world["tenant_id"]
    item_id = world["item_id"]
    bin_id = world["bin_id"]
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    with factory() as session:
        writer = SqlAlchemyOutboxWriter(session)
        writer.append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type="inventory.adjusted",
                aggregate_type="inventory_item",
                aggregate_id=item_id,
                payload={"item_id": str(item_id), "bin_id": str(bin_id)},
            ),
        )
        session.commit()
        lag_before = outbox_lag_seconds(session, tenant_id=tenant_id)
        assert lag_before >= 0.0

    with factory() as session:
        outcome = run_stock_projector_for_tenant(session=session, tenant_id=tenant_id)
        assert outcome.processed >= 1

    with factory() as session:
        row = session.execute(
            text(
                "SELECT quantity FROM read_model_stock_on_hand"
                " WHERE tenant_id = :tenant_id AND item_id = :item_id AND bin_id = :bin_id"
            ),
            {"tenant_id": tenant_id, "item_id": item_id, "bin_id": bin_id},
        ).one()
        assert Decimal(str(row[0])) == Decimal("0")


def test_concurrent_projectors_do_not_double_process(db_engine: Engine) -> None:
    """Two projector replicas serialize on the checkpoint (NFR-6.1 / NFR-6.2)."""
    import threading

    world = _seed_bin_world(db_engine)
    tenant_id = world["tenant_id"]
    item_id = world["item_id"]
    bin_id = world["bin_id"]
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    event_count = 8

    with factory() as session:
        writer = SqlAlchemyOutboxWriter(session)
        for index in range(event_count):
            writer.append(
                tenant_id=tenant_id,
                request=OutboxAppendRequest(
                    event_type="inventory.adjusted",
                    aggregate_type="inventory_item",
                    aggregate_id=item_id,
                    payload={"item_id": str(item_id), "bin_id": str(bin_id), "n": index},
                ),
            )
        session.commit()

    outcomes: list[int] = []
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def _run() -> None:
        session = factory()
        try:
            barrier.wait(timeout=10)
            outcome = run_stock_projector_for_tenant(session=session, tenant_id=tenant_id)
            outcomes.append(outcome.processed)
        except BaseException as exc:  # noqa: BLE001 — surface to main thread
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=_run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not errors, errors
    assert sum(outcomes) == event_count
    assert sorted(outcomes)[0] == 0 or sum(outcomes) == event_count


def test_concurrent_outbox_relays_skip_locked(db_engine: Engine) -> None:
    """Two relay replicas claim disjoint pending rows (NFR-6.1)."""
    import threading

    from piggies_vetpharma_track.infrastructure.workers.outbox_relay import (
        run_outbox_relay_for_tenant,
    )

    world = _seed_bin_world(db_engine)
    tenant_id = world["tenant_id"]
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    with factory() as session:
        writer = SqlAlchemyOutboxWriter(session)
        for index in range(6):
            writer.append(
                tenant_id=tenant_id,
                request=OutboxAppendRequest(
                    event_type="test.event",
                    aggregate_type="test",
                    aggregate_id=uuid.uuid4(),
                    payload={"n": index},
                ),
            )
        session.commit()

    published: list[int] = []
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def _run() -> None:
        session = factory()
        try:
            barrier.wait(timeout=10)
            outcome = run_outbox_relay_for_tenant(session=session, tenant_id=tenant_id, batch_size=10)
            published.append(outcome.published)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=_run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not errors, errors
    assert sum(published) == 6
