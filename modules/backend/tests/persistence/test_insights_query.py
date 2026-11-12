"""The Insights SQL adapter reproduces the hand-checked figures of ``support.insights_world``."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.domain.insights import FactFilter
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import SqlAlchemyInsightsQuery
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from support.insights_world import AS_OF, World, build_world

D = Decimal
JUNE = {"start": date(2026, 6, 1), "end": date(2026, 6, 30)}
MAY = {"start": date(2026, 5, 1), "end": date(2026, 5, 31)}
EVERYTHING = FactFilter()


@pytest.fixture(name="world")
def _world(db_engine: Engine) -> World:
    return build_world(db_engine, slug="insights-adapter")


@pytest.fixture(name="query")
def _query(db_engine: Engine, world: World) -> Iterator[SqlAlchemyInsightsQuery]:
    session: Session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    set_tenant_rls_context(session, world.tenant_id)
    try:
        yield SqlAlchemyInsightsQuery(session)
    finally:
        session.close()


def _by_currency(result: object) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    for row in result.rows:  # type: ignore[attr-defined]
        totals[row.currency] = totals.get(row.currency, D(0)) + row.amount
    return totals


def test_spend_is_priced_at_what_was_paid_and_grouped_per_currency(
    query: SqlAlchemyInsightsQuery, world: World
) -> None:
    def received(scope: FactFilter = EVERYTHING, group_by: str = "none", **extra: object):  # type: ignore[no-untyped-def]
        return query.received_spend(tenant_id=world.tenant_id, scope=scope, group_by=group_by, **{**JUNE, **extra})

    assert _by_currency(received()) == {"USD": D(1550), "COP": D(2_200_000)}
    assert _by_currency(received(**MAY)) == {"USD": D(200)}

    assert {(r.group.code, r.currency): r.amount for r in received(group_by="supplier").rows} == {
        ("SUP1", "USD"): D(1100),
        ("SUP2", "USD"): D(450),
        ("SUP3", "COP"): D(2_200_000),
    }
    assert {(r.group.code, r.currency): r.amount for r in received(group_by="site").rows} == {
        ("SITE-A", "USD"): D(1550),
        ("SITE-A", "COP"): D(200_000),
        ("SITE-B", "COP"): D(2_000_000),
    }
    assert {(r.group.code, r.currency) for r in received(group_by="barn").rows} == {
        ("A1", "USD"),
        ("A1", "COP"),
        ("B1", "COP"),
    }

    series = received(bucket="day").series
    assert {p.bucket_start: p.amount for p in series if p.currency == "USD"} == {
        date(2026, 6, 3): D(1100),
        date(2026, 6, 6): D(450),
    }

    committed = query.committed_spend(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="none", **JUNE)
    assert _by_currency(committed) == {"USD": D(1450), "COP": D(2_200_000)}  # cancelled orders are excluded

    variance = query.price_variance(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="supplier", **JUNE)
    found = {(r.group.code, r.currency): r.variance for r in variance}
    assert found[("SUP1", "USD")] == D(100)  # 100 * (11 - 10)
    assert found.get(("SUP2", "USD"), D(0)) == 0


def test_consumption_and_waste_use_the_lot_receipt_cost(query: SqlAlchemyInsightsQuery, world: World) -> None:
    consumed = query.consumed_cost(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="none", **JUNE)
    assert _by_currency(consumed) == {"USD": D(440), "COP": D(2_000_000)}
    waste = query.waste_cost(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="none", **JUNE)
    assert _by_currency(waste) == {"USD": D(55)}
    assert [row.reason_code for row in waste.rows] == ["spill"]
    assert waste.rows[0].movements == 1

    rows = query.movement_quantities(tenant_id=world.tenant_id, scope=EVERYTHING, movement_type="consumption", **JUNE)
    found = {(r.place.item_code, r.place.site_code): r.quantity for r in rows}
    assert found == {("MED", "SITE-A"): D(40), ("FEED", "SITE-B"): D(900), ("FEED", "SITE-A"): D(100)}  # absolute


def test_stock_nets_every_leg_values_at_lot_cost_and_can_be_read_as_of_a_day(
    query: SqlAlchemyInsightsQuery, world: World
) -> None:
    rows = query.stock_on_hand(tenant_id=world.tenant_id, scope=EVERYTHING, as_of=AS_OF)
    found = {(r.place.item_code, r.place.site_code): (r.quantity, r.value, r.currency) for r in rows}
    assert found[("MED", "SITE-A")] == (D(125), D(1255), "USD")  # 20@10 + 55@11 + 50@9
    assert found[("FEED", "SITE-B")] == (D(100), D(200_000), "COP")
    assert ("FEED", "SITE-A") not in found  # fully consumed: no row; the handler adds stock-outs from demand

    earlier = query.stock_on_hand(tenant_id=world.tenant_id, scope=EVERYTHING, as_of=datetime(2026, 6, 9, tzinfo=UTC))
    assert sum(r.quantity for r in earlier if r.place.item_code == "MED") == D(170)  # before the 10 and 12 June legs

    lots = {lot.lot_code: lot for lot in query.lots_on_hand(tenant_id=world.tenant_id, scope=EVERYTHING, as_of=AS_OF)}
    assert set(lots) == {"LOT-A0", "LOT-A1", "LOT-A2", "LOT-B1"}  # LOT-A3 is empty
    assert (lots["LOT-A1"].quantity, lots["LOT-A1"].value) == (D(55), D(605))
    assert lots["LOT-A1"].expiry_date == date(2026, 7, 15)
    assert lots["LOT-B1"].expiry_date is None


def test_purchase_lines_contrast_receipts_with_use_of_the_same_lots(
    query: SqlAlchemyInsightsQuery, world: World
) -> None:
    rows = {
        (row.item_code, row.supplier_code, row.site_code): row
        for row in query.purchase_line_facts(tenant_id=world.tenant_id, scope=EVERYTHING, as_of=AS_OF, **JUNE)
    }
    # May receipt and the cancelled order are outside the June window.
    assert set(rows) == {
        ("MED", "SUP1", "SITE-A"),
        ("MED", "SUP2", "SITE-A"),
        ("FEED", "SUP3", "SITE-A"),
        ("FEED", "SUP3", "SITE-B"),
    }
    med = rows[("MED", "SUP1", "SITE-A")]
    assert (med.ordered_qty, med.received_qty, med.consumed_qty, med.wasted_qty, med.on_hand_qty) == (
        D(100),
        D(100),
        D(40),
        D(5),
        D(55),
    )
    assert med.ordered_unit_cost == D(10)
    assert med.received_unit_cost == D(11)
    assert med.expiring_qty == D(55)  # LOT-A1 expires 15 July, inside 30 days of 30 June
    assert (
        rows[("MED", "SUP2", "SITE-A")].received_qty,
        rows[("MED", "SUP2", "SITE-A")].consumed_qty,
        rows[("MED", "SUP2", "SITE-A")].on_hand_qty,
    ) == (D(50), D(0), D(50))
    feed_b = rows[("FEED", "SUP3", "SITE-B")]
    assert (feed_b.received_qty, feed_b.consumed_qty, feed_b.on_hand_qty) == (D(1000), D(900), D(100))


def test_site_class_and_supplier_filters_apply_to_orders_and_legs(query: SqlAlchemyInsightsQuery, world: World) -> None:
    def received(scope: FactFilter) -> dict[str, Decimal]:
        return _by_currency(query.received_spend(tenant_id=world.tenant_id, scope=scope, group_by="none", **JUNE))

    only_b = FactFilter(site_ids=(world.site_b,))
    assert received(only_b) == {"COP": D(2_000_000)}
    stock = query.stock_on_hand(tenant_id=world.tenant_id, scope=only_b, as_of=AS_OF)
    assert {r.place.site_code for r in stock} == {"SITE-B"}

    assert received(FactFilter(item_classes=("feed_ingredient",))) == {"COP": D(2_200_000)}

    sup2 = FactFilter(supplier_ids=(world.sup2,))
    assert received(sup2) == {"USD": D(450)}
    committed = query.committed_spend(tenant_id=world.tenant_id, scope=sup2, group_by="none", **JUNE)
    assert _by_currency(committed) == {"USD": D(450)}


def test_currency_filter_keeps_one_currency_across_legs_and_orders(
    query: SqlAlchemyInsightsQuery, world: World
) -> None:
    usd = FactFilter(currency="USD")
    cop = FactFilter(currency="COP")

    assert _by_currency(query.received_spend(tenant_id=world.tenant_id, scope=usd, group_by="none", **JUNE)) == {
        "USD": D(1550)
    }
    assert _by_currency(query.received_spend(tenant_id=world.tenant_id, scope=cop, group_by="none", **JUNE)) == {
        "COP": D(2_200_000)
    }
    assert _by_currency(query.committed_spend(tenant_id=world.tenant_id, scope=usd, group_by="none", **JUNE)) == {
        "USD": D(1450)
    }
    assert {row.currency for row in query.stock_on_hand(tenant_id=world.tenant_id, scope=usd, as_of=AS_OF)} == {"USD"}
    assert {
        row.currency for row in query.price_variance(tenant_id=world.tenant_id, scope=cop, group_by="none", **JUNE)
    } == {"COP"}
    assert {
        row.currency for row in query.price_variance(tenant_id=world.tenant_id, scope=usd, group_by="none", **JUNE)
    } == {"USD"}
    rollups, lots = query.expiry_rollups(
        tenant_id=world.tenant_id,
        scope=usd,
        as_of=AS_OF,
        today=AS_OF.date(),
        boundaries=(30, 60, 90),
        limit=50,
    )
    assert {row.currency for row in rollups if row.currency is not None} <= {"USD"}
    assert {lot.currency for lot in lots if lot.currency is not None} <= {"USD"}
