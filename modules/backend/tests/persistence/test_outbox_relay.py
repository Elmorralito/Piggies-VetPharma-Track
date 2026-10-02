"""FR-9.2 / NFR-3.2 — transactional outbox + Postgres-polling relay."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    ConsumeInventoryCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import (
    OUTBOX_STATUS_PENDING,
    OUTBOX_STATUS_PUBLISHED,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_consumer import (
    SqlAlchemyInventoryConsumer,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import (
    SqlAlchemyOutboxWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_settings_repository import (
    SqlAlchemyTenantSettingsRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.infrastructure.workers.outbox_relay import (
    run_outbox_relay_for_tenant,
)
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def _insert_tenant(engine: Engine) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": "Outbox Co", "slug": f"outbox-{tenant_id.hex[:8]}"},
        )
    return tenant_id


def _insert_bin_hierarchy(engine: Engine, *, tenant_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    site_id, barn_id, pen_id, bin_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S1', 'Site')"),
            {"t": tenant_id, "id": site_id},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :site, 'B1', 'Barn')"),
            {"t": tenant_id, "id": barn_id, "site": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :barn, 'P1', 'Pen')"),
            {"t": tenant_id, "id": pen_id, "barn": barn_id},
        )
        conn.execute(
            text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :pen, 'BIN1', 'Bin')"),
            {"t": tenant_id, "id": bin_id, "pen": pen_id},
        )
    return site_id, bin_id


def _insert_item(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
    item_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom, is_active
                )
                VALUES (:t, :id, :code, 'Supply', :cls, 'ea', true)
                """
            ),
            {
                "t": tenant_id,
                "id": item_id,
                "code": f"CODE-{item_id.hex[:6]}",
                "cls": ITEM_CLASS_SUPPLY,
            },
        )
    return item_id


def test_outbox_written_in_same_transaction_as_consume(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    _site_id, bin_id = _insert_bin_hierarchy(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    lot_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, received_at
                )
                VALUES (:t, :id, :item, :bin, 'L1', :at)
                """
            ),
            {
                "t": tenant_id,
                "id": lot_id,
                "item": item_id,
                "bin": bin_id,
                "at": datetime(2026, 1, 1, tzinfo=UTC),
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
                    :t, :id, :item, :bin, :lot, 'transfer_in',
                    20, 'ea', :at
                )
                """
            ),
            {
                "t": tenant_id,
                "id": uuid.uuid4(),
                "item": item_id,
                "bin": bin_id,
                "lot": lot_id,
                "at": datetime(2026, 1, 1, tzinfo=UTC),
            },
        )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        handler = ConsumeInventoryHandler(
            consumer=SqlAlchemyInventoryConsumer(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uom=UomCompatibilityService(
                catalog=SqlAlchemyUomCatalogRepository(session), items=SqlAlchemyCatalogQuery(session)
            ),
            settings=SqlAlchemyTenantSettingsRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        handler.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("5"),
                quantity_uom="ea",
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    with db_engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT event_type, publish_status, attempt_count
                FROM outbox_event
                WHERE tenant_id = :t AND event_type = 'inventory.consumed'
                """
            ),
            {"t": tenant_id},
        ).one()
    assert row.event_type == "inventory.consumed"
    assert row.publish_status == OUTBOX_STATUS_PENDING
    assert row.attempt_count == 0


def test_relay_retries_and_marks_published_only_on_success(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        writer = SqlAlchemyOutboxWriter(session)
        event_id = writer.append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type="test.event",
                aggregate_type="test",
                aggregate_id=uuid.uuid4(),
                payload={"n": 1},
            ),
        )
        session.commit()
    finally:
        session.close()

    attempts: list[int] = []

    def flaky_sink(event) -> bool:
        attempts.append(event.attempt_count)
        if len(attempts) == 1:
            raise RuntimeError("broker down")
        return True

    session = factory()
    try:
        outcome = run_outbox_relay_for_tenant(
            session=session,
            tenant_id=tenant_id,
            sink=flaky_sink,
        )
    finally:
        session.close()
    assert outcome.claimed == 1
    assert outcome.published == 0
    assert outcome.failed == 1

    with db_engine.connect() as conn:
        status, count, err = conn.execute(
            text(
                "SELECT publish_status, attempt_count, last_error FROM outbox_event WHERE tenant_id = :t AND id = :id"
            ),
            {"t": tenant_id, "id": event_id},
        ).one()
    assert status == OUTBOX_STATUS_PENDING
    assert count == 1
    assert err and "broker down" in err

    session = factory()
    try:
        outcome = run_outbox_relay_for_tenant(
            session=session,
            tenant_id=tenant_id,
            sink=flaky_sink,
        )
    finally:
        session.close()
    assert outcome.published == 1
    assert outcome.failed == 0

    with db_engine.connect() as conn:
        status, count = conn.execute(
            text("SELECT publish_status, attempt_count FROM outbox_event WHERE tenant_id = :t AND id = :id"),
            {"t": tenant_id, "id": event_id},
        ).one()
    assert status == OUTBOX_STATUS_PUBLISHED
    assert count == 2


def test_ledger_write_survives_broker_outage(db_engine: Engine) -> None:
    """NFR-3.1: consumption commits even when the outbox sink/broker is down."""
    tenant_id = _insert_tenant(db_engine)
    _, bin_id = _insert_bin_hierarchy(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    lot_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, received_at
                )
                VALUES (:t, :id, :item, :bin, 'L1', :at)
                """
            ),
            {
                "t": tenant_id,
                "id": lot_id,
                "item": item_id,
                "bin": bin_id,
                "at": datetime(2026, 1, 1, tzinfo=UTC),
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
                    :t, :id, :item, :bin, :lot, 'transfer_in',
                    20, 'ea', :at
                )
                """
            ),
            {
                "t": tenant_id,
                "id": uuid.uuid4(),
                "item": item_id,
                "bin": bin_id,
                "lot": lot_id,
                "at": datetime(2026, 1, 1, tzinfo=UTC),
            },
        )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        handler = ConsumeInventoryHandler(
            consumer=SqlAlchemyInventoryConsumer(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uom=UomCompatibilityService(
                catalog=SqlAlchemyUomCatalogRepository(session), items=SqlAlchemyCatalogQuery(session)
            ),
            settings=SqlAlchemyTenantSettingsRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        handler.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("5"),
                quantity_uom="ea",
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    def down_sink(_event) -> bool:
        raise RuntimeError("broker unavailable")

    session = factory()
    try:
        outcome = run_outbox_relay_for_tenant(
            session=session,
            tenant_id=tenant_id,
            sink=down_sink,
        )
    finally:
        session.close()
    assert outcome.published == 0
    assert outcome.failed >= 1

    with db_engine.connect() as conn:
        balance = conn.execute(
            text(
                """
                SELECT coalesce(sum(quantity), 0) FROM input_transaction
                WHERE tenant_id = :t AND item_id = :item AND bin_id = :bin
                """
            ),
            {"t": tenant_id, "item": item_id, "bin": bin_id},
        ).scalar_one()
        status = conn.execute(
            text(
                """
                SELECT publish_status FROM outbox_event
                WHERE tenant_id = :t AND event_type = 'inventory.consumed'
                """
            ),
            {"t": tenant_id},
        ).scalar_one()
    assert Decimal(str(balance)) == Decimal("15")
    assert status == OUTBOX_STATUS_PENDING
