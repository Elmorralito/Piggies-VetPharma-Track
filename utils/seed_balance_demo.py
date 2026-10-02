#!/usr/bin/env python3
"""Seed richer dummy ledger/PO history for the Balance (consumption-tracking) module.

Targets the local ``demo`` tenant (create it first with
``utils/bootstrap_tenant.py``). Safe to re-run:

* Base pack (``ANTISEP`` + ``NORTH``) seeds once.
* Chart-QA pack (``BALQA``) seeds once with dense weekly history so the
  moving-average band and outliers are easy to see on Months · By Weeks.

Usage (from repo root)::

    DATABASE_URL=postgresql+psycopg://piggies:piggies@localhost:5432/piggies \\
      python3 utils/bootstrap_tenant.py --slug demo --name Demo \\
      --admin-email admin@demo.test --admin-password local-dev-password

    DATABASE_URL=postgresql+psycopg://piggies:piggies@localhost:5432/piggies \\
      python3 utils/seed_balance_demo.py
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

TENANT_SLUG = "demo"
MARKER_ITEM = "ANTISEP"
CHART_QA_ITEM = "BALQA"


def _uid() -> uuid.UUID:
    return uuid.uuid4()


def _at(year: int, month: int, day: int, hour: int = 17) -> datetime:
    # 17:00 UTC is midday America/Bogota — keeps site-local buckets on the intended date.
    return datetime(year, month, day, hour, 0, tzinfo=UTC)


def _monday_on_or_before(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _week_midday(monday: date) -> datetime:
    """Wednesday 17:00 UTC of the ISO week starting ``monday``."""
    mid = monday + timedelta(days=2)
    return _at(mid.year, mid.month, mid.day)


def _load_demo_context(conn: Connection) -> dict[str, Any]:
    tenant = conn.execute(
        text("SELECT id FROM tenant WHERE slug = :slug"),
        {"slug": TENANT_SLUG},
    ).one_or_none()
    if tenant is None:
        raise SystemExit(f"tenant '{TENANT_SLUG}' not found — run utils/bootstrap_tenant.py first")

    tenant_id = tenant.id
    site = conn.execute(
        text("SELECT id FROM site WHERE tenant_id = :t AND code = 'HQ'"),
        {"t": tenant_id},
    ).one()
    feed = conn.execute(
        text("SELECT id FROM inventory_item WHERE tenant_id = :t AND code = 'FEED'"),
        {"t": tenant_id},
    ).one()
    bin_row = conn.execute(
        text(
            """
            SELECT b.id
            FROM bin b
            JOIN pen p ON p.tenant_id = b.tenant_id AND p.id = b.pen_id
            JOIN barn br ON br.tenant_id = p.tenant_id AND br.id = p.barn_id
            WHERE b.tenant_id = :t AND br.site_id = :site AND b.code = 'BIN1'
            """
        ),
        {"t": tenant_id, "site": site.id},
    ).one()
    supplier = conn.execute(
        text("SELECT id FROM supplier WHERE tenant_id = :t ORDER BY code LIMIT 1"),
        {"t": tenant_id},
    ).one()
    user = conn.execute(
        text("SELECT id FROM app_user WHERE tenant_id = :t ORDER BY email LIMIT 1"),
        {"t": tenant_id},
    ).one()
    feed_lot = conn.execute(
        text(
            """
            SELECT id FROM inventory_lot
            WHERE tenant_id = :t AND item_id = :item AND bin_id = :bin
            ORDER BY received_at
            LIMIT 1
            """
        ),
        {"t": tenant_id, "item": feed.id, "bin": bin_row.id},
    ).one()
    return {
        "tenant_id": tenant_id,
        "hq_id": site.id,
        "feed_id": feed.id,
        "bin_id": bin_row.id,
        "supplier_id": supplier.id,
        "user_id": user.id,
        "feed_lot_id": feed_lot.id,
    }


def _item_exists(conn: Connection, *, tenant_id: uuid.UUID, code: str) -> bool:
    return (
        conn.execute(
            text("SELECT 1 FROM inventory_item WHERE tenant_id = :t AND code = :code"),
            {"t": tenant_id, "code": code},
        ).first()
        is not None
    )


def _site_by_code(conn: Connection, *, tenant_id: uuid.UUID, code: str) -> uuid.UUID | None:
    row = conn.execute(
        text("SELECT id FROM site WHERE tenant_id = :t AND code = :code"),
        {"t": tenant_id, "code": code},
    ).one_or_none()
    return row.id if row else None


def _bin_for_site(conn: Connection, *, tenant_id: uuid.UUID, site_id: uuid.UUID) -> uuid.UUID:
    return (
        conn.execute(
            text(
                """
            SELECT b.id
            FROM bin b
            JOIN pen p ON p.tenant_id = b.tenant_id AND p.id = b.pen_id
            JOIN barn br ON br.tenant_id = p.tenant_id AND br.id = p.barn_id
            WHERE b.tenant_id = :t AND br.site_id = :site AND b.code = 'BIN1'
            """
            ),
            {"t": tenant_id, "site": site_id},
        )
        .one()
        .id
    )


def _insert_item(conn: Connection, *, tenant_id: uuid.UUID, code: str, name: str) -> uuid.UUID:
    item_id = _uid()
    conn.execute(
        text(
            """
            INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
            VALUES (:t, :id, :code, :name, 'supply', 'ea')
            """
        ),
        {"t": tenant_id, "id": item_id, "code": code, "name": name},
    )
    return item_id


def _insert_site_tree(
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    site_code: str,
    site_name: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    site_id, barn_id, pen_id, bin_id = _uid(), _uid(), _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO site (tenant_id, id, code, name, timezone)
            VALUES (:t, :id, :code, :name, 'America/Bogota')
            """
        ),
        {"t": tenant_id, "id": site_id, "code": site_code, "name": site_name},
    )
    conn.execute(
        text(
            """
            INSERT INTO barn (tenant_id, id, site_id, code, name)
            VALUES (:t, :id, :site, 'B1', 'Barn 1')
            """
        ),
        {"t": tenant_id, "id": barn_id, "site": site_id},
    )
    conn.execute(
        text(
            """
            INSERT INTO pen (tenant_id, id, barn_id, code, name)
            VALUES (:t, :id, :barn, 'P1', 'Pen 1')
            """
        ),
        {"t": tenant_id, "id": pen_id, "barn": barn_id},
    )
    conn.execute(
        text(
            """
            INSERT INTO bin (tenant_id, id, pen_id, code, name)
            VALUES (:t, :id, :pen, 'BIN1', 'Bin 1')
            """
        ),
        {"t": tenant_id, "id": bin_id, "pen": pen_id},
    )
    return site_id, bin_id


def _seed_opening_stock(
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    quantity: Decimal,
    when: datetime,
    lot_code: str,
) -> uuid.UUID:
    lot_id, txn_id = _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO inventory_lot (
                tenant_id, id, item_id, bin_id, lot_code, expiry_date, received_at
            )
            VALUES (:t, :id, :item, :bin, :lot, :expiry, :when)
            """
        ),
        {
            "t": tenant_id,
            "id": lot_id,
            "item": item_id,
            "bin": bin_id,
            "lot": lot_code,
            "expiry": date(2027, 12, 31),
            "when": when,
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
                :qty, 'ea', :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": txn_id,
            "item": item_id,
            "bin": bin_id,
            "lot": lot_id,
            "qty": quantity,
            "when": when,
        },
    )
    return lot_id


def _consume(
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    lot_id: uuid.UUID,
    quantity: Decimal,
    when: datetime,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, occurred_at
            )
            VALUES (
                :t, :id, :item, :bin, :lot, 'consumption',
                :qty, 'ea', :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": _uid(),
            "item": item_id,
            "bin": bin_id,
            "lot": lot_id,
            "qty": -abs(quantity),
            "when": when,
        },
    )


def _confirm_po(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    supplier_id: uuid.UUID,
    site_id: uuid.UUID,
    item_id: uuid.UUID,
    po_number: str,
    qty: Decimal,
    confirmed_at: datetime,
    unit_cost: Decimal = Decimal("2.50"),
) -> uuid.UUID:
    po_id, line_id = _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO purchase_order (
                tenant_id, id, supplier_id, destination_site_id, po_number, confirmed_at
            )
            VALUES (:t, :id, :supplier, :site, :po, :when)
            """
        ),
        {
            "t": tenant_id,
            "id": po_id,
            "supplier": supplier_id,
            "site": site_id,
            "po": po_number,
            "when": confirmed_at,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO purchase_order_line (
                tenant_id, id, purchase_order_id, line_number, item_id,
                qty_ordered, qty_uom, unit_cost, currency
            )
            VALUES (
                :t, :id, :po, 1, :item,
                :qty, 'ea', :cost, 'USD'
            )
            """
        ),
        {
            "t": tenant_id,
            "id": line_id,
            "po": po_id,
            "item": item_id,
            "qty": qty,
            "cost": unit_cost,
        },
    )
    return line_id


def _receive_line(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    line_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    quantity: Decimal,
    when: datetime,
    lot_code: str,
    unit_cost: Decimal = Decimal("2.50"),
) -> uuid.UUID:
    lot_id, receipt_id, txn_id = _uid(), _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO inventory_lot (
                tenant_id, id, item_id, bin_id, purchase_order_line_id,
                lot_code, expiry_date, received_at
            )
            VALUES (
                :t, :id, :item, :bin, :line,
                :lot, :expiry, :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": lot_id,
            "item": item_id,
            "bin": bin_id,
            "line": line_id,
            "lot": lot_code,
            "expiry": date(2027, 12, 31),
            "when": when,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO purchase_order_line_receipt (
                tenant_id, id, purchase_order_line_id, inventory_lot_id,
                quantity, qty_uom, unit_cost, currency, received_at
            )
            VALUES (
                :t, :id, :line, :lot,
                :qty, 'ea', :cost, 'USD', :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": receipt_id,
            "line": line_id,
            "lot": lot_id,
            "qty": quantity,
            "cost": unit_cost,
            "when": when,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, unit_cost, currency, occurred_at,
                purchase_order_line_receipt_id, actor_user_id
            )
            VALUES (
                :t, :id, :item, :bin, :lot, 'receipt',
                :qty, 'ea', :cost, 'USD', :when,
                :receipt, :actor
            )
            """
        ),
        {
            "t": tenant_id,
            "id": txn_id,
            "item": item_id,
            "bin": bin_id,
            "lot": lot_id,
            "qty": quantity,
            "cost": unit_cost,
            "when": when,
            "receipt": receipt_id,
            "actor": actor_user_id,
        },
    )
    return lot_id


def _seed_base_pack(conn: Connection, ctx: dict[str, Any]) -> bool:  # pylint: disable=too-many-locals
    """ANTISEP + NORTH site pack (monthly alert stories). Returns True when seeded."""
    tenant_id = ctx["tenant_id"]
    if _item_exists(conn, tenant_id=tenant_id, code=MARKER_ITEM):
        return False

    north_id, north_bin = _insert_site_tree(
        conn,
        tenant_id=tenant_id,
        site_code="NORTH",
        site_name="North nursery",
    )
    antisep_id = _insert_item(
        conn,
        tenant_id=tenant_id,
        code=MARKER_ITEM,
        name="Barn antiseptic",
    )
    feed_north_lot = _seed_opening_stock(
        conn,
        tenant_id=tenant_id,
        item_id=ctx["feed_id"],
        bin_id=north_bin,
        quantity=Decimal(500),
        when=_at(2026, 5, 2),
        lot_code="L-FEED-NORTH",
    )
    antisep_hq_lot = _seed_opening_stock(
        conn,
        tenant_id=tenant_id,
        item_id=antisep_id,
        bin_id=ctx["bin_id"],
        quantity=Decimal(800),
        when=_at(2026, 4, 15),
        lot_code="L-ANTISEP",
    )

    for day, qty in (
        (_at(2026, 5, 12), Decimal(8)),
        (_at(2026, 6, 14), Decimal(9)),
        (_at(2026, 9, 26), Decimal(1)),
        (_at(2026, 9, 27), Decimal(2)),
        (_at(2026, 9, 28), Decimal(3)),
        (_at(2026, 9, 29), Decimal(4)),
        (_at(2026, 9, 30), Decimal(5)),
    ):
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=ctx["feed_id"],
            bin_id=ctx["bin_id"],
            lot_id=ctx["feed_lot_id"],
            quantity=qty,
            when=day,
        )

    for index, (confirm, receive, ordered, received) in enumerate(
        (
            (_at(2026, 7, 2), _at(2026, 7, 8), Decimal(20), Decimal(18)),
            (_at(2026, 8, 4), _at(2026, 8, 10), Decimal(22), Decimal(22)),
            (_at(2026, 9, 1), _at(2026, 9, 6), Decimal(30), Decimal(28)),
        ),
        start=2,
    ):
        line_id = _confirm_po(
            conn,
            tenant_id=tenant_id,
            supplier_id=ctx["supplier_id"],
            site_id=ctx["hq_id"],
            item_id=ctx["feed_id"],
            po_number=f"BAL-FEED-{index:02d}",
            qty=ordered,
            confirmed_at=confirm,
        )
        _receive_line(
            conn,
            tenant_id=tenant_id,
            line_id=line_id,
            item_id=ctx["feed_id"],
            bin_id=ctx["bin_id"],
            actor_user_id=ctx["user_id"],
            quantity=received,
            when=receive,
            lot_code=f"L-FEED-R{index:02d}",
        )

    for when, qty in (
        (_at(2026, 7, 10), Decimal(6)),
        (_at(2026, 8, 11), Decimal(6)),
        (_at(2026, 9, 9), Decimal(7)),
        (_at(2026, 10, 1), Decimal(4)),
    ):
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=ctx["feed_id"],
            bin_id=north_bin,
            lot_id=feed_north_lot,
            quantity=qty,
            when=when,
        )
    north_line = _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=ctx["supplier_id"],
        site_id=north_id,
        item_id=ctx["feed_id"],
        po_number="BAL-FEED-NORTH-01",
        qty=Decimal(12),
        confirmed_at=_at(2026, 9, 20),
    )
    _receive_line(
        conn,
        tenant_id=tenant_id,
        line_id=north_line,
        item_id=ctx["feed_id"],
        bin_id=north_bin,
        actor_user_id=ctx["user_id"],
        quantity=Decimal(12),
        when=_at(2026, 9, 22),
        lot_code="L-FEED-NORTH-R01",
    )

    for when, qty in (
        (_at(2026, 6, 5), Decimal(20)),
        (_at(2026, 7, 5), Decimal(21)),
        (_at(2026, 8, 5), Decimal(19)),
        (_at(2026, 9, 5), Decimal(20)),
        (_at(2026, 10, 1), Decimal(5)),
    ):
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=antisep_id,
            bin_id=ctx["bin_id"],
            lot_id=antisep_hq_lot,
            quantity=qty,
            when=when,
        )
    for index, (confirm, receive, qty) in enumerate(
        (
            (_at(2026, 6, 1), _at(2026, 6, 3), Decimal(25)),
            (_at(2026, 7, 1), _at(2026, 7, 3), Decimal(24)),
            (_at(2026, 8, 1), _at(2026, 8, 3), Decimal(26)),
            (_at(2026, 9, 2), _at(2026, 9, 4), Decimal(25)),
        ),
        start=1,
    ):
        line_id = _confirm_po(
            conn,
            tenant_id=tenant_id,
            supplier_id=ctx["supplier_id"],
            site_id=ctx["hq_id"],
            item_id=antisep_id,
            po_number=f"BAL-ANT-{index:02d}",
            qty=qty,
            confirmed_at=confirm,
            unit_cost=Decimal("4.00"),
        )
        _receive_line(
            conn,
            tenant_id=tenant_id,
            line_id=line_id,
            item_id=antisep_id,
            bin_id=ctx["bin_id"],
            actor_user_id=ctx["user_id"],
            quantity=qty,
            when=receive,
            lot_code=f"L-ANT-R{index:02d}",
            unit_cost=Decimal("4.00"),
        )
    _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=ctx["supplier_id"],
        site_id=ctx["hq_id"],
        item_id=antisep_id,
        po_number="BAL-ANT-05",
        qty=Decimal(40),
        confirmed_at=_at(2026, 10, 1, hour=18),
        unit_cost=Decimal("4.00"),
    )
    return True


def _seed_chart_qa_pack(conn: Connection, ctx: dict[str, Any]) -> bool:  # pylint: disable=too-many-locals
    """Dense weekly BALQA series for chart MA / variance verification. Returns True when seeded."""
    tenant_id = ctx["tenant_id"]
    if _item_exists(conn, tenant_id=tenant_id, code=CHART_QA_ITEM):
        return False

    north_id = _site_by_code(conn, tenant_id=tenant_id, code="NORTH")
    if north_id is None:
        north_id, _ = _insert_site_tree(
            conn,
            tenant_id=tenant_id,
            site_code="NORTH",
            site_name="North nursery",
        )
    north_bin = _bin_for_site(conn, tenant_id=tenant_id, site_id=north_id)

    item_id = _insert_item(
        conn,
        tenant_id=tenant_id,
        code=CHART_QA_ITEM,
        name="Balance chart QA vitamin",
    )
    hq_lot = _seed_opening_stock(
        conn,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=ctx["bin_id"],
        quantity=Decimal(2500),
        when=_at(2026, 5, 4),
        lot_code="L-BALQA-HQ",
    )
    north_lot = _seed_opening_stock(
        conn,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=north_bin,
        quantity=Decimal(800),
        when=_at(2026, 5, 5),
        lot_code="L-BALQA-NORTH",
    )

    # 16 ISO weeks ending the week of 2026-09-28 (Monday 2026-06-15 … 2026-09-28).
    # Steady ~12 ea/week keeps the 3-period ±25% band around 9–15; week 12 spikes above;
    # week 15 dips soft (below band once that week is closed); current week stays mid-band.
    hq_weekly_consumed = (
        11,
        12,
        12,
        13,
        11,
        12,
        12,
        13,
        12,
        11,
        12,
        30,  # clear above-band outlier (prior MA ≈12 → upper 15)
        12,
        12,
        5,  # soft week (below band after close)
        12,  # current-ish week within band
    )
    first_monday = date(2026, 6, 15)
    assert _monday_on_or_before(first_monday) == first_monday

    for offset, qty in enumerate(hq_weekly_consumed):
        monday = first_monday + timedelta(weeks=offset)
        when = _week_midday(monday)
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=ctx["bin_id"],
            lot_id=hq_lot,
            quantity=Decimal(qty),
            when=when,
        )
        # Matching ordered/received each week so all three series chart cleanly.
        ordered = Decimal(qty if qty < 20 else 14)
        line_id = _confirm_po(
            conn,
            tenant_id=tenant_id,
            supplier_id=ctx["supplier_id"],
            site_id=ctx["hq_id"],
            item_id=item_id,
            po_number=f"BAL-QA-HQ-{offset + 1:02d}",
            qty=ordered,
            confirmed_at=when - timedelta(hours=6),
            unit_cost=Decimal("1.25"),
        )
        _receive_line(
            conn,
            tenant_id=tenant_id,
            line_id=line_id,
            item_id=item_id,
            bin_id=ctx["bin_id"],
            actor_user_id=ctx["user_id"],
            quantity=ordered,
            when=when - timedelta(hours=2),
            lot_code=f"L-BALQA-R{offset + 1:02d}",
            unit_cost=Decimal("1.25"),
        )

    # Extra open PO in the latest week → ordered spike without matching receipt.
    _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=ctx["supplier_id"],
        site_id=ctx["hq_id"],
        item_id=item_id,
        po_number="BAL-QA-HQ-OPEN",
        qty=Decimal(28),
        confirmed_at=_at(2026, 9, 30, hour=18),
        unit_cost=Decimal("1.25"),
    )

    # NORTH: quieter 8-week trail with one above-band receive/consume pair.
    north_weeks = (5, 5, 6, 5, 5, 18, 5, 4)
    north_first = date(2026, 8, 10)
    for offset, qty in enumerate(north_weeks):
        monday = north_first + timedelta(weeks=offset)
        when = _week_midday(monday)
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=north_bin,
            lot_id=north_lot,
            quantity=Decimal(qty),
            when=when,
        )
        line_id = _confirm_po(
            conn,
            tenant_id=tenant_id,
            supplier_id=ctx["supplier_id"],
            site_id=north_id,
            item_id=item_id,
            po_number=f"BAL-QA-N-{offset + 1:02d}",
            qty=Decimal(qty),
            confirmed_at=when - timedelta(hours=5),
            unit_cost=Decimal("1.25"),
        )
        _receive_line(
            conn,
            tenant_id=tenant_id,
            line_id=line_id,
            item_id=item_id,
            bin_id=north_bin,
            actor_user_id=ctx["user_id"],
            quantity=Decimal(qty),
            when=when - timedelta(hours=1),
            lot_code=f"L-BALQA-N-R{offset + 1:02d}",
            unit_cost=Decimal("1.25"),
        )

    # Day-level FEED texture so Days window also has a continuous series.
    for day, qty in (
        (_at(2026, 9, 15), Decimal(2)),
        (_at(2026, 9, 16), Decimal(2)),
        (_at(2026, 9, 17), Decimal(3)),
        (_at(2026, 9, 18), Decimal(2)),
        (_at(2026, 9, 19), Decimal(8)),  # day outlier vs ~2–3
        (_at(2026, 9, 20), Decimal(2)),
        (_at(2026, 9, 21), Decimal(2)),
        (_at(2026, 9, 22), Decimal(3)),
        (_at(2026, 9, 23), Decimal(2)),
        (_at(2026, 9, 24), Decimal(2)),
        (_at(2026, 9, 25), Decimal(3)),
    ):
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=ctx["feed_id"],
            bin_id=ctx["bin_id"],
            lot_id=ctx["feed_lot_id"],
            quantity=qty,
            when=day,
        )

    return True


def seed(engine: Engine) -> None:
    with engine.begin() as conn:
        ctx = _load_demo_context(conn)
        seeded_base = _seed_base_pack(conn, ctx)
        seeded_qa = _seed_chart_qa_pack(conn, ctx)

    lines = ["Balance demo seed:"]
    if seeded_base:
        lines.append(f"  - base pack: site NORTH + item {MARKER_ITEM} (monthly alert stories)")
    else:
        lines.append(f"  - base pack skipped ({MARKER_ITEM} already present)")
    if seeded_qa:
        lines.append(
            f"  - chart QA pack: item {CHART_QA_ITEM} @ HQ/NORTH "
            "(16 steady weeks, week-12 above-band spike, week-15 soft dip, open PO)"
        )
        lines.append("  - extra FEED day-level September consumes (incl. Sep 19 outlier)")
    else:
        lines.append(f"  - chart QA pack skipped ({CHART_QA_ITEM} already present)")
    if not seeded_base and not seeded_qa:
        lines.append("  Nothing new inserted. Delete BALQA (and/or ANTISEP) to re-seed.")
    print("\n".join(lines))


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    engine = create_engine(url)
    try:
        seed(engine)
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
