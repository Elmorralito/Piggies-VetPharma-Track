"""Ledger edge cases the Insights and tracking adapters must agree on.

Corrections net out, dates are bucketed in each site's own timezone, and stage resolves from
the nearest location node. Figures build on ``support.insights_world``.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.domain.insights import FactFilter
from piggies_vetpharma_track.infrastructure.persistence.repositories.consumption_tracking import (
    SqlAlchemyConsumptionTrackingQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import SqlAlchemyInsightsQuery
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from support.insights_world import AS_OF, World, at, build_world

D = Decimal
JUNE = {"start": date(2026, 6, 1), "end": date(2026, 6, 30)}
MAY = {"start": date(2026, 5, 1), "end": date(2026, 5, 31)}
EVERYTHING = FactFilter()


@pytest.fixture(name="session")
def _session(db_engine: Engine) -> Iterator[Session]:
    session: Session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()


def _queries(session: Session, world: World) -> tuple[SqlAlchemyInsightsQuery, SqlAlchemyConsumptionTrackingQuery]:
    session.rollback()  # new adapters per step: they cache balances and names for the transaction
    set_tenant_rls_context(session, world.tenant_id)
    return SqlAlchemyInsightsQuery(session), SqlAlchemyConsumptionTrackingQuery(session)


def _lot(engine: Engine, world: World, code: str) -> uuid.UUID:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT id FROM inventory_lot WHERE tenant_id = :t AND lot_code = :c"),
            {"t": world.tenant_id, "c": code},
        ).scalar_one()


def _leg(  # pylint: disable=too-many-arguments
    engine: Engine,
    world: World,
    *,
    lot: uuid.UUID,
    item: uuid.UUID,
    bin_id: uuid.UUID,
    kind: str,
    quantity: int,
    when: datetime,
    corrects: uuid.UUID | None = None,
) -> uuid.UUID:
    leg = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, "
                "quantity_uom, occurred_at, corrects_transaction_id) "
                "VALUES (:t, :i, :it, :b, :l, :k, :q, 'u', :w, :c)"
            ),
            {
                "t": world.tenant_id,
                "i": leg,
                "it": item,
                "b": bin_id,
                "l": lot,
                "k": kind,
                "q": quantity,
                "w": when,
                "c": corrects,
            },
        )
    return leg


def _by_currency(result: object) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    for row in result.rows:  # type: ignore[attr-defined]
        totals[row.currency] = totals.get(row.currency, D(0)) + row.amount
    return totals


def _tracked(tracking: SqlAlchemyConsumptionTrackingQuery, world: World) -> dict[tuple[str, str, date], Decimal]:
    rows = tracking.period_totals(
        tenant_id=world.tenant_id,
        granularity="month",
        since=datetime(2026, 4, 1, tzinfo=UTC),
        until=datetime(2026, 7, 31, tzinfo=UTC),
        scope=EVERYTHING,
    )
    return {(r.scope.item_code, r.scope.site_code, r.period_start): r.consumed for r in rows}


# ----------------------------------------------------------------------- corrections


def test_corrections_net_out_and_an_unlinked_adjustment_is_not_a_reversal(db_engine: Engine, session: Session) -> None:
    world = build_world(db_engine, slug="edges-corrections")
    lot_a1 = _lot(db_engine, world, "LOT-A1")
    common = {"lot": lot_a1, "item": world.med, "bin_id": world.bin_a}

    def stock_of_med_a(insights: SqlAlchemyInsightsQuery) -> Decimal:
        stock = insights.stock_on_hand(tenant_id=world.tenant_id, scope=EVERYTHING, as_of=AS_OF)
        return {(r.place.item_code, r.place.site_code): r.quantity for r in stock}[("MED", "SITE-A")]

    # A reversed consumption and its correction net to nothing, in every figure.
    mistake = _leg(db_engine, world, **common, kind="consumption", quantity=-30, when=at(2026, 6, 15))
    _leg(db_engine, world, **common, kind="adjustment", quantity=30, when=at(2026, 6, 28), corrects=mistake)
    insights, tracking = _queries(session, world)
    consumed = insights.consumed_cost(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="none", **JUNE)
    assert _by_currency(consumed) == {"USD": D(440), "COP": D(2_000_000)}  # unchanged by the pair
    quantities = insights.movement_quantities(
        tenant_id=world.tenant_id, scope=EVERYTHING, movement_type="consumption", **JUNE
    )
    assert {(r.place.item_code, r.place.site_code): r.quantity for r in quantities}[("MED", "SITE-A")] == D(40)
    assert stock_of_med_a(insights) == D(125)
    assert _tracked(tracking, world)[("MED", "SITE-A", date(2026, 6, 1))] == D(40)

    # So does a reversed waste leg.
    spill = _leg(db_engine, world, **common, kind="waste", quantity=-10, when=at(2026, 6, 14))
    _leg(db_engine, world, **common, kind="adjustment", quantity=10, when=at(2026, 6, 16), corrects=spill)
    insights, _ = _queries(session, world)
    waste = insights.waste_cost(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="none", **JUNE)
    assert _by_currency(waste) == {"USD": D(55)}
    assert sum(row.movements for row in waste.rows) == 1

    # An adjustment that corrects nothing is a real stock change, not a reversal.
    _leg(db_engine, world, **common, kind="adjustment", quantity=-5, when=at(2026, 6, 18))
    insights, _ = _queries(session, world)
    consumed = insights.consumed_cost(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="none", **JUNE)
    assert _by_currency(consumed)["USD"] == D(440)
    assert stock_of_med_a(insights) == D(120)


# ------------------------------------------------------------------------ timezones


def test_each_site_buckets_by_its_own_timezone(db_engine: Engine, session: Session) -> None:
    world = build_world(db_engine, slug="edges-timezones")
    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE site SET timezone = 'America/Bogota' WHERE tenant_id = :t AND id = :i"),
            {"t": world.tenant_id, "i": world.site_b},
        )
    lot_b1, lot_a1 = _lot(db_engine, world, "LOT-B1"), _lot(db_engine, world, "LOT-A1")
    feed_b = {"lot": lot_b1, "item": world.feed, "bin_id": world.bin_b, "kind": "consumption"}
    _leg(db_engine, world, **feed_b, quantity=-10, when=datetime(2026, 7, 1, 3, tzinfo=UTC))  # 30 Jun, 22:00 Bogotá
    _leg(db_engine, world, **feed_b, quantity=-7, when=datetime(2026, 6, 1, 3, tzinfo=UTC))  # 31 May, 22:00 Bogotá
    _leg(
        db_engine,
        world,
        lot=lot_a1,
        item=world.med,
        bin_id=world.bin_a,
        kind="consumption",
        quantity=-3,
        when=datetime(2026, 7, 1, 3, tzinfo=UTC),  # 1 Jul at the UTC site
    )
    insights, tracking = _queries(session, world)

    def quantities(span: dict[str, date]) -> dict[tuple[str, str], Decimal]:
        rows = insights.movement_quantities(
            tenant_id=world.tenant_id, scope=EVERYTHING, movement_type="consumption", **span
        )
        return {(r.place.item_code, r.place.site_code): r.quantity for r in rows}

    june, may = quantities(JUNE), quantities(MAY)
    assert june[("FEED", "SITE-B")] == D(910)
    assert june[("MED", "SITE-A")] == D(40)
    assert may == {("FEED", "SITE-B"): D(7)}

    daily = insights.consumed_cost(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="none", bucket="day", **JUNE)
    cop = {point.bucket_start: point.amount for point in daily.series if point.currency == "COP"}
    assert cop == {date(2026, 6, 20): D(1_800_000), date(2026, 6, 25): D(200_000), date(2026, 6, 30): D(20_000)}

    tracked = _tracked(tracking, world)
    assert tracked[("FEED", "SITE-B", date(2026, 6, 1))] == D(910)
    assert tracked[("FEED", "SITE-B", date(2026, 5, 1))] == D(7)
    assert tracked[("MED", "SITE-A", date(2026, 7, 1))] == D(3)


# ---------------------------------------------------------------------------- stage


def _stage(engine: Engine, world: World, code: str) -> uuid.UUID:
    stage = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO production_stage (tenant_id, id, code, name) VALUES (:t, :i, :c, :c)"),
            {"t": world.tenant_id, "i": stage, "c": code},
        )
    return stage


def _set_stage(engine: Engine, world: World, table: str, node: uuid.UUID, stage: uuid.UUID) -> None:
    assert table in {"site", "barn", "bin"}
    with engine.begin() as conn:
        conn.execute(
            text(f"UPDATE {table} SET production_stage_id = :s WHERE tenant_id = :t AND id = :i"),  # noqa: S608
            {"s": stage, "t": world.tenant_id, "i": node},
        )


def test_stage_comes_from_the_nearest_node_and_orders_follow_the_site_only(db_engine: Engine, session: Session) -> None:
    world = build_world(db_engine, slug="edges-stage")
    grow, finish = _stage(db_engine, world, "GROW"), _stage(db_engine, world, "FINISH")
    only_grow = FactFilter(stage_ids=(grow,))

    # Places without a stage group together.
    _set_stage(db_engine, world, "barn", world.barn_a, grow)
    insights, _ = _queries(session, world)
    by_stage = insights.consumed_cost(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="stage", **JUNE)
    found = {(r.group.code, r.group.name, r.currency): r.amount for r in by_stage.rows}
    assert found[("none", "No stage", "COP")] == D(1_800_000)
    assert found[("GROW", "GROW", "USD")] == D(440)

    # A purchase order has no barn, so a barn's stage cannot reach it; its site's stage does.
    committed = insights.committed_spend(tenant_id=world.tenant_id, scope=only_grow, group_by="none", **JUNE)
    assert _by_currency(committed) == {}
    _set_stage(db_engine, world, "site", world.site_a, grow)
    insights, _ = _queries(session, world)
    committed = insights.committed_spend(tenant_id=world.tenant_id, scope=only_grow, group_by="none", **JUNE)
    assert _by_currency(committed) == {"USD": D(1450), "COP": D(200_000)}

    # Each site takes the stage of its own nearest node.
    _set_stage(db_engine, world, "site", world.site_b, finish)
    insights, _ = _queries(session, world)
    received = insights.received_spend(tenant_id=world.tenant_id, scope=EVERYTHING, group_by="stage", **JUNE)
    assert {(r.group.code, r.currency): r.amount for r in received.rows} == {
        ("GROW", "USD"): D(1550),
        ("GROW", "COP"): D(200_000),
        ("FINISH", "COP"): D(2_000_000),
    }

    _set_stage(db_engine, world, "bin", world.bin_b, grow)  # a bin beats its site
    insights, _ = _queries(session, world)
    consumed = insights.consumed_cost(tenant_id=world.tenant_id, scope=only_grow, group_by="none", **JUNE)
    assert _by_currency(consumed) == {"USD": D(440), "COP": D(2_000_000)}
    stock = insights.stock_on_hand(tenant_id=world.tenant_id, scope=only_grow, as_of=AS_OF)
    assert {r.place.stage_code for r in stock} == {"GROW"}
