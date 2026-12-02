"""Ordered totals are in the item's base unit, so they compare with received and consumed ledger quantities."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.domain.insights import FactFilter
from piggies_vetpharma_track.infrastructure.persistence.repositories.consumption_tracking import (
    SqlAlchemyConsumptionTrackingQuery,
)

_INVOICE_DAY = date(2026, 6, 10)  # a Wednesday; its week starts Monday 2026-06-08
_WEEK_START = date(2026, 6, 8)


def _seed_tenant_site_supplier(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    tenant_id, site_id, supplier_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'T', :slug)"),
            {"id": tenant_id, "slug": f"units-{tenant_id.hex[:8]}"},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'HQ', 'HQ')"),
            {"t": tenant_id, "id": site_id},
        )
        conn.execute(
            text("INSERT INTO supplier (tenant_id, id, code, name) VALUES (:t, :id, 'S', 'S')"),
            {"t": tenant_id, "id": supplier_id},
        )
    return tenant_id, site_id, supplier_id


def _seed_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    code: str,
    item_class: str,
    base_uom: str,
    sack_weight: Decimal | None = None,
) -> uuid.UUID:
    item_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom) "
                "VALUES (:t, :id, :code, :code, :item_class, :base_uom)"
            ),
            {"t": tenant_id, "id": item_id, "code": code, "item_class": item_class, "base_uom": base_uom},
        )
        if item_class == "feed_ingredient":
            conn.execute(
                text(
                    "INSERT INTO feed_ingredient (tenant_id, id, item_class, sack_weight) "
                    "VALUES (:t, :id, 'feed_ingredient', :sack_weight)"
                ),
                {"t": tenant_id, "id": item_id, "sack_weight": sack_weight},
            )
    return item_id


def _seed_order_line(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
    supplier_id: uuid.UUID,
    item_id: uuid.UUID,
    qty: str,
    uom: str,
) -> None:
    po_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, "
                "po_number, confirmed_at, invoice_date) "
                "VALUES (:t, :id, :supplier, :site, :po, :confirmed, :invoice)"
            ),
            {
                "t": tenant_id,
                "id": po_id,
                "supplier": supplier_id,
                "site": site_id,
                "po": f"PO-{po_id.hex[:8]}",
                "confirmed": datetime(2026, 12, 2, 12, 0, tzinfo=UTC),
                "invoice": _INVOICE_DAY,
            },
        )
        conn.execute(
            text(
                "INSERT INTO purchase_order_line (tenant_id, id, purchase_order_id, line_number, item_id, "
                "qty_ordered, qty_uom, unit_cost, currency) "
                "VALUES (:t, :id, :po, 1, :item, :qty, :uom, 1, 'USD')"
            ),
            {"t": tenant_id, "id": uuid.uuid4(), "po": po_id, "item": item_id, "qty": Decimal(qty), "uom": uom},
        )


def _ordered_by_item(session: Session, tenant_id: uuid.UUID) -> dict[uuid.UUID, tuple[Decimal, str]]:
    totals = SqlAlchemyConsumptionTrackingQuery(session).period_totals(
        tenant_id=tenant_id,
        granularity="week",
        since=datetime(2026, 6, 1, tzinfo=UTC),
        until=datetime(2026, 6, 30, tzinfo=UTC),
        scope=FactFilter(),
    )
    assert {total.period_start for total in totals} == {_WEEK_START}
    return {total.scope.item_id: (total.ordered, total.scope.quantity_uom) for total in totals}


def test_sack_lines_are_ordered_in_kg_by_sack_weight(db_engine: Engine) -> None:
    tenant_id, site_id, supplier_id = _seed_tenant_site_supplier(db_engine)
    ten_kg = _seed_item(
        db_engine, tenant_id=tenant_id, code="TEN", item_class="feed_ingredient", base_uom="kg", sack_weight=Decimal(10)
    )
    twenty_five_kg = _seed_item(
        db_engine,
        tenant_id=tenant_id,
        code="TWENTYFIVE",
        item_class="feed_ingredient",
        base_uom="kg",
        sack_weight=Decimal(25),
    )
    for item_id in (ten_kg, twenty_five_kg):
        _seed_order_line(
            db_engine,
            tenant_id=tenant_id,
            site_id=site_id,
            supplier_id=supplier_id,
            item_id=item_id,
            qty="2",
            uom="sack",
        )
    # Same item and week, a line already in kg: both contribute to one total.
    _seed_order_line(
        db_engine, tenant_id=tenant_id, site_id=site_id, supplier_id=supplier_id, item_id=ten_kg, qty="5", uom="kg"
    )

    session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    try:
        ordered = _ordered_by_item(session, tenant_id)
    finally:
        session.close()

    assert ordered[ten_kg] == (Decimal(25), "kg")  # 2 sack x 10 kg + 5 kg
    assert ordered[twenty_five_kg] == (Decimal(50), "kg")  # 2 sack x 25 kg


def test_lines_already_in_base_unit_are_unchanged(db_engine: Engine) -> None:
    tenant_id, site_id, supplier_id = _seed_tenant_site_supplier(db_engine)
    gloves = _seed_item(db_engine, tenant_id=tenant_id, code="GLOVES", item_class="supply", base_uom="ea")
    _seed_order_line(
        db_engine, tenant_id=tenant_id, site_id=site_id, supplier_id=supplier_id, item_id=gloves, qty="7", uom="ea"
    )

    session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    try:
        ordered = _ordered_by_item(session, tenant_id)
    finally:
        session.close()

    assert ordered[gloves] == (Decimal(7), "ea")
