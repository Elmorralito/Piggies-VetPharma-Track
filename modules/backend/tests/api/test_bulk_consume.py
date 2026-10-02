"""Bulk FEFO consume request/handler tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    BulkConsumeInventoryCommand,
    BulkConsumeInventoryLineCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.lots import InsufficientStockError
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_consumer import (
    SqlAlchemyInventoryConsumer,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_settings_repository import (
    SqlAlchemyTenantSettingsRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.presentation.api.schemas.stock import ConsumeInventoryRequestBody
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def test_request_body_normalizes_legacy_single_item() -> None:
    body = ConsumeInventoryRequestBody.model_validate(
        {
            "item_id": str(uuid.uuid4()),
            "bin_id": str(uuid.uuid4()),
            "quantity": "5",
            "quantity_uom": "kg",
            "occurred_at": "2026-06-01T12:00:00Z",
        },
    )
    assert body.lines is not None
    assert len(body.lines) == 1
    assert body.lines[0].quantity == Decimal("5")


def test_request_body_accepts_lines() -> None:
    item_a = uuid.uuid4()
    item_b = uuid.uuid4()
    body = ConsumeInventoryRequestBody.model_validate(
        {
            "bin_id": str(uuid.uuid4()),
            "occurred_at": "2026-06-01T12:00:00Z",
            "lines": [
                {"item_id": str(item_a), "quantity": "1", "quantity_uom": "kg"},
                {"item_id": str(item_b), "quantity": "2", "quantity_uom": "ea"},
            ],
        },
    )
    assert len(body.resolved_lines()) == 2


def test_request_body_rejects_empty() -> None:
    with pytest.raises(ValidationError):
        ConsumeInventoryRequestBody.model_validate(
            {
                "bin_id": str(uuid.uuid4()),
                "occurred_at": "2026-06-01T12:00:00Z",
            },
        )


def _seed_two_items(engine: Engine) -> dict[str, object]:
    tenant_id = uuid.uuid4()
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    item_a = uuid.uuid4()
    item_b = uuid.uuid4()
    lot_a = uuid.uuid4()
    lot_b = uuid.uuid4()
    received_at = datetime(2026, 1, 1, tzinfo=UTC)

    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": "T", "slug": f"t-{tenant_id.hex[:8]}"},
        )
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
        for item_id, code in ((item_a, "A"), (item_b, "B")):
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_item (
                        tenant_id, id, code, name, item_class, base_uom
                    ) VALUES (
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
        for lot_id, item_id, qty in (
            (lot_a, item_a, Decimal("10")),
            (lot_b, item_b, Decimal("10")),
        ):
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_lot (
                        tenant_id, id, item_id, bin_id, lot_code, received_at
                    ) VALUES (
                        :tenant_id, :id, :item_id, :bin_id, :lot_code, :received_at
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": lot_id,
                    "item_id": item_id,
                    "lot_code": f"L-{lot_id.hex[:6]}",
                    "bin_id": bin_id,
                    "received_at": received_at,
                },
            )
            txn_id = uuid.uuid4()
            conn.execute(
                text(
                    """
                    INSERT INTO input_transaction (
                        tenant_id, id, item_id, bin_id, lot_id, movement_type,
                        quantity, quantity_uom, occurred_at
                    ) VALUES (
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
                    "quantity": qty,
                    "occurred_at": received_at,
                },
            )

    return {
        "tenant_id": tenant_id,
        "bin_id": bin_id,
        "item_a": item_a,
        "item_b": item_b,
    }


def test_bulk_consume_two_items(db_engine: Engine) -> None:
    world = _seed_two_items(db_engine)
    tenant_id = world["tenant_id"]
    assert isinstance(tenant_id, uuid.UUID)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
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
        result = handler.handle_bulk(
            context=auth_context_for(tenant_id=tenant_id),
            command=BulkConsumeInventoryCommand(
                bin_id=world["bin_id"],  # type: ignore[arg-type]
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                lines=(
                    BulkConsumeInventoryLineCommand(
                        item_id=world["item_a"],  # type: ignore[arg-type]
                        quantity=Decimal("3"),
                        quantity_uom="ea",
                    ),
                    BulkConsumeInventoryLineCommand(
                        item_id=world["item_b"],  # type: ignore[arg-type]
                        quantity=Decimal("4"),
                        quantity_uom="ea",
                    ),
                ),
            ),
        )
        assert len(result.lines) == 2
        assert len(result.legs) >= 2
    finally:
        session.close()


def test_bulk_consume_rolls_back_when_second_line_fails(db_engine: Engine) -> None:
    world = _seed_two_items(db_engine)
    tenant_id = world["tenant_id"]
    assert isinstance(tenant_id, uuid.UUID)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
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
        with pytest.raises(InsufficientStockError):
            handler.handle_bulk(
                context=auth_context_for(tenant_id=tenant_id),
                command=BulkConsumeInventoryCommand(
                    bin_id=world["bin_id"],  # type: ignore[arg-type]
                    occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                    lines=(
                        BulkConsumeInventoryLineCommand(
                            item_id=world["item_a"],  # type: ignore[arg-type]
                            quantity=Decimal("3"),
                            quantity_uom="ea",
                        ),
                        BulkConsumeInventoryLineCommand(
                            item_id=world["item_b"],  # type: ignore[arg-type]
                            quantity=Decimal("999"),
                            quantity_uom="ea",
                        ),
                    ),
                ),
            )
        # First line must not remain committed after rollback.
        on_hand = session.execute(
            text(
                """
                SELECT COALESCE(SUM(quantity), 0)
                FROM input_transaction
                WHERE tenant_id = :tenant_id AND item_id = :item_id AND bin_id = :bin_id
                """
            ),
            {
                "tenant_id": tenant_id,
                "item_id": world["item_a"],
                "bin_id": world["bin_id"],
            },
        ).scalar_one()
        assert Decimal(str(on_hand)) == Decimal("10")
    finally:
        session.close()
