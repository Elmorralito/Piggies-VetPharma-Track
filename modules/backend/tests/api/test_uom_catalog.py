"""UoM catalog same-type rule tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    ConsumeInventoryCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.catalog.errors import UomTypeMismatchError, UomUnknownError
from piggies_vetpharma_track.domain.catalog.uom import assert_same_uom_type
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
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def test_assert_same_uom_type_rejects_mismatch() -> None:
    base = uuid.uuid4()
    other = uuid.uuid4()
    with pytest.raises(UomTypeMismatchError):
        assert_same_uom_type(
            base_uom="dose",
            quantity_uom="kg",
            base_type_id=base,
            quantity_type_id=other,
        )


def _seed_dose_item(engine: Engine) -> dict[str, object]:
    tenant_id = uuid.uuid4()
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    item_id = uuid.uuid4()
    lot_id = uuid.uuid4()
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
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                ) VALUES (
                    :tenant_id, :id, 'DOSE-1', 'Dose item', :item_class, 'dose'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_SUPPLY,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, received_at
                ) VALUES (
                    :tenant_id, :id, :item_id, :bin_id, 'L1', :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "received_at": received_at,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO input_transaction (
                    tenant_id, id, item_id, bin_id, lot_id, movement_type,
                    quantity, quantity_uom, occurred_at
                ) VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_id, 'transfer_in',
                    20, 'dose', :occurred_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_id": lot_id,
                "occurred_at": received_at,
            },
        )
    return {"tenant_id": tenant_id, "bin_id": bin_id, "item_id": item_id}


def test_consume_rejects_cross_type_uom(db_engine: Engine) -> None:
    world = _seed_dose_item(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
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
        with pytest.raises(UomTypeMismatchError):
            handler.handle(
                context=auth_context_for(tenant_id=world["tenant_id"]),  # type: ignore[arg-type]
                command=ConsumeInventoryCommand(
                    item_id=world["item_id"],  # type: ignore[arg-type]
                    bin_id=world["bin_id"],  # type: ignore[arg-type]
                    quantity=Decimal("1"),
                    quantity_uom="kg",
                    occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                ),
            )
    finally:
        session.close()


def test_consume_allows_same_type_doses(db_engine: Engine) -> None:
    world = _seed_dose_item(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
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
            context=auth_context_for(tenant_id=world["tenant_id"]),  # type: ignore[arg-type]
            command=ConsumeInventoryCommand(
                item_id=world["item_id"],  # type: ignore[arg-type]
                bin_id=world["bin_id"],  # type: ignore[arg-type]
                quantity=Decimal("2"),
                quantity_uom="doses",
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
            ),
        )
        assert len(result.legs) >= 1
    finally:
        session.close()


def test_unknown_uom_rejected(db_engine: Engine) -> None:
    world = _seed_dose_item(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        svc = UomCompatibilityService(
            catalog=SqlAlchemyUomCatalogRepository(session),
            items=SqlAlchemyCatalogQuery(session),
        )
        with pytest.raises(UomUnknownError):
            svc.assert_base_uom(tenant_id=world["tenant_id"], base_uom="not-a-unit")  # type: ignore[arg-type]
    finally:
        session.close()
