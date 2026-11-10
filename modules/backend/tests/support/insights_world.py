"""A small, hand-checkable world for the Insights tests.

Dates are fixed (June 2026, ``AS_OF`` = 30 June) so every expected figure below can be
verified by reading this file. All times are UTC.

Site A (barn A1)                          Site B (barn B1)
  MED  = supply, ea                         FEED = feed_ingredient, kg
  FEED = feed_ingredient, kg

Receipts (qty @ paid cost; order line cost in brackets):
  MED  A  SUP1 USD  20 @ 10.00           received 11 May          lot LOT-A0, expires 2027-01-01
  MED  A  SUP1 USD 100 @ 11.00 (10.00)   received  3 Jun          lot LOT-A1, expires 15 Jul  (15 days)
  MED  A  SUP2 USD  50 @  9.00 ( 9.00)   received  6 Jun          lot LOT-A2, expired 20 Jun (still on hand)
  FEED B  SUP3 COP 1000 @ 2000 (2000)    received  5 Jun          lot LOT-B1, no expiry date
  FEED A  SUP3 COP 100 @ 2000 (2000)     received  1 Jun          lot LOT-A3, no expiry date
  MED  A  SUP1 USD 999 @ 10.00           cancelled order, never received

Other legs:
  MED  A  consumption -40 (10 Jun, LOT-A1)   waste -5 'spill' (12 Jun, LOT-A1)
  FEED B  consumption -900 (20 Jun)           -> 100 kg left, 30 kg/day, ~3.3 days of cover (at risk)
  FEED A  consumption -100 (25 Jun)           -> 0 left but still used (stock-out)

Expected on 30 June, range 1-30 June:
  received spend      USD 1550 (100*11 + 50*9)      COP 2,200,000        previous (May) USD 200
  committed spend     USD 1450 (1000 + 450)         COP 2,200,000        cancelled order excluded
  consumed cost       USD 440  (40 * 11)            COP 1,800,000 + 200,000 = 2,000,000
  waste cost          USD 55   (5 * 11)             rate 55 / (440 + 55) = 11.11 %
  stock on hand       MED A 125 ea (20 + 55 + 50), USD 1255 (20*10 + 55*11 + 50*9); FEED B 100 kg, COP 200,000
  price variance      SUP1 +USD 100 on 100 receipts-worth (paid 11.00, ordered 10.00)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher

AS_OF = datetime(2026, 6, 30, 12, 0, tzinfo=UTC)
AS_OF_PARAM = "2026-06-30T12:00:00Z"
PASSWORD = "s3cret-password"
_HASH = Argon2PasswordHasher().hash(PASSWORD)

ROLE_CODES = ("tenant_admin", "director", "inventory_manager", "veterinarian", "viewer_nocost")


def at(year: int, month: int, day: int, hour: int = 9) -> datetime:
    """A UTC timestamp."""
    return datetime(year, month, day, hour, tzinfo=UTC)


@dataclass
class World:  # pylint: disable=too-many-instance-attributes
    """Ids of everything the tests refer to."""

    tenant_id: uuid.UUID
    slug: str
    roles: dict[str, uuid.UUID] = field(default_factory=dict)
    site_a: uuid.UUID = field(default_factory=uuid.uuid4)
    site_b: uuid.UUID = field(default_factory=uuid.uuid4)
    barn_a: uuid.UUID = field(default_factory=uuid.uuid4)
    barn_b: uuid.UUID = field(default_factory=uuid.uuid4)
    bin_a: uuid.UUID = field(default_factory=uuid.uuid4)
    bin_b: uuid.UUID = field(default_factory=uuid.uuid4)
    med: uuid.UUID = field(default_factory=uuid.uuid4)
    feed: uuid.UUID = field(default_factory=uuid.uuid4)
    sup1: uuid.UUID = field(default_factory=uuid.uuid4)
    sup2: uuid.UUID = field(default_factory=uuid.uuid4)
    sup3: uuid.UUID = field(default_factory=uuid.uuid4)
    users: dict[str, uuid.UUID] = field(default_factory=dict)


def _exec(conn: Connection, sql: str, **params: object) -> None:
    conn.execute(text(sql), params)


def _location(conn: Connection, w: World) -> None:
    for site, barn, bin_id, code in ((w.site_a, w.barn_a, w.bin_a, "A"), (w.site_b, w.barn_b, w.bin_b, "B")):
        pen = uuid.uuid4()
        _exec(
            conn,
            "INSERT INTO site (tenant_id, id, code, name, timezone) VALUES (:t,:i,:c,:n,'UTC')",
            t=w.tenant_id,
            i=site,
            c=f"SITE-{code}",
            n=f"Site {code}",
        )
        _exec(
            conn,
            "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t,:i,:s,:c,:n)",
            t=w.tenant_id,
            i=barn,
            s=site,
            c=f"{code}1",
            n=f"Barn {code}1",
        )
        _exec(
            conn,
            "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t,:i,:b,:c,:n)",
            t=w.tenant_id,
            i=pen,
            b=barn,
            c=f"{code}1-P",
            n="Pen",
        )
        _exec(
            conn,
            "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t,:i,:p,:c,:n)",
            t=w.tenant_id,
            i=bin_id,
            p=pen,
            c=f"{code}1-BIN",
            n="Bin",
        )


def _catalog(conn: Connection, w: World) -> None:
    for supplier, code in ((w.sup1, "SUP1"), (w.sup2, "SUP2"), (w.sup3, "SUP3")):
        _exec(
            conn,
            "INSERT INTO supplier (tenant_id, id, code, name, is_active) VALUES (:t,:i,:c,:n,true)",
            t=w.tenant_id,
            i=supplier,
            c=code,
            n=f"Supplier {code}",
        )
    for item, code, cls, uom in ((w.med, "MED", "supply", "ea"), (w.feed, "FEED", "feed_ingredient", "kg")):
        ref = uuid.uuid4()
        _exec(
            conn,
            "INSERT INTO reference_product (tenant_id, id, code, name, item_class, base_uom, is_active) "
            "VALUES (:t,:i,:c,:c,:cls,:u,true)",
            t=w.tenant_id,
            i=ref,
            c=f"REF-{code}",
            cls=cls,
            u=uom,
        )
        _exec(
            conn,
            "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom, is_active, "
            "reference_product_id) VALUES (:t,:i,:c,:c,:cls,:u,true,:r)",
            t=w.tenant_id,
            i=item,
            c=code,
            cls=cls,
            u=uom,
            r=ref,
        )
        if cls == "feed_ingredient":
            _exec(
                conn,
                "INSERT INTO feed_ingredient (tenant_id, id, item_class) VALUES (:t,:i,'feed_ingredient')",
                t=w.tenant_id,
                i=item,
            )


def _purchase(  # pylint: disable=too-many-arguments,too-many-locals
    conn: Connection,
    w: World,
    *,
    supplier: uuid.UUID,
    site: uuid.UUID,
    bin_id: uuid.UUID,
    item: uuid.UUID,
    uom: str,
    currency: str,
    ordered_qty: int,
    ordered_cost: float,
    confirmed: datetime | None,
    cancelled: datetime | None = None,
    receipt_qty: int | None = None,
    paid_cost: float | None = None,
    received: datetime | None = None,
    lot_code: str | None = None,
    expiry: date | None = None,
) -> uuid.UUID | None:
    """One PO with one line and, when ``receipt_qty`` is given, one receipt that creates a lot."""
    po, line = uuid.uuid4(), uuid.uuid4()
    _exec(
        conn,
        "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number, "
        "confirmed_at, cancelled_at) VALUES (:t,:i,:s,:d,:n,:c,:x)",
        t=w.tenant_id,
        i=po,
        s=supplier,
        d=site,
        n=f"PO-{po.hex[:8]}",
        c=confirmed,
        x=cancelled,
    )
    _exec(
        conn,
        "INSERT INTO purchase_order_line (tenant_id, id, purchase_order_id, line_number, item_id, "
        "qty_ordered, qty_uom, unit_cost, currency) VALUES (:t,:i,:p,1,:it,:q,:u,:c,:cur)",
        t=w.tenant_id,
        i=line,
        p=po,
        it=item,
        q=ordered_qty,
        u=uom,
        c=ordered_cost,
        cur=currency,
    )
    if receipt_qty is None:
        return None
    lot, receipt = uuid.uuid4(), uuid.uuid4()
    _exec(
        conn,
        "INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, purchase_order_line_id, lot_code, "
        "expiry_date, received_at) VALUES (:t,:i,:it,:b,:l,:c,:e,:r)",
        t=w.tenant_id,
        i=lot,
        it=item,
        b=bin_id,
        l=line,
        c=lot_code,
        e=expiry,
        r=received,
    )
    _exec(
        conn,
        "INSERT INTO purchase_order_line_receipt (tenant_id, id, purchase_order_line_id, inventory_lot_id, "
        "quantity, qty_uom, unit_cost, currency, received_at) VALUES (:t,:i,:l,:lot,:q,:u,:c,:cur,:r)",
        t=w.tenant_id,
        i=receipt,
        l=line,
        lot=lot,
        q=receipt_qty,
        u=uom,
        c=paid_cost,
        cur=currency,
        r=received,
    )
    _exec(
        conn,
        "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, "
        "quantity_uom, unit_cost, currency, occurred_at, purchase_order_line_receipt_id) "
        "VALUES (:t,:i,:it,:b,:lot,'receipt',:q,:u,:c,:cur,:r,:rc)",
        t=w.tenant_id,
        i=uuid.uuid4(),
        it=item,
        b=bin_id,
        lot=lot,
        q=receipt_qty,
        u=uom,
        c=paid_cost,
        cur=currency,
        r=received,
        rc=receipt,
    )
    return lot


def _leg(
    conn: Connection,
    w: World,
    *,
    lot: uuid.UUID,
    item: uuid.UUID,
    bin_id: uuid.UUID,
    kind: str,
    quantity: int,
    uom: str,
    when: datetime,
    reason: str | None = None,
) -> None:
    _exec(
        conn,
        "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, "
        "quantity_uom, occurred_at, reason_code) VALUES (:t,:i,:it,:b,:lot,:k,:q,:u,:w,:r)",
        t=w.tenant_id,
        i=uuid.uuid4(),
        it=item,
        b=bin_id,
        lot=lot,
        k=kind,
        q=quantity,
        u=uom,
        w=when,
        r=reason,
    )


def _flows(conn: Connection, w: World) -> None:  # pylint: disable=too-many-locals
    a = {"site": w.site_a, "bin_id": w.bin_a}
    b = {"site": w.site_b, "bin_id": w.bin_b}
    lot_a0 = _purchase(
        conn,
        w,
        supplier=w.sup1,
        **a,
        item=w.med,
        uom="ea",
        currency="USD",
        ordered_qty=20,
        ordered_cost=10.0,
        confirmed=at(2026, 5, 10),
        receipt_qty=20,
        paid_cost=10.0,
        received=at(2026, 5, 11),
        lot_code="LOT-A0",
        expiry=date(2027, 1, 1),
    )
    lot_a1 = _purchase(
        conn,
        w,
        supplier=w.sup1,
        **a,
        item=w.med,
        uom="ea",
        currency="USD",
        ordered_qty=100,
        ordered_cost=10.0,
        confirmed=at(2026, 6, 2),
        receipt_qty=100,
        paid_cost=11.0,
        received=at(2026, 6, 3),
        lot_code="LOT-A1",
        expiry=date(2026, 7, 15),
    )
    lot_a2 = _purchase(
        conn,
        w,
        supplier=w.sup2,
        **a,
        item=w.med,
        uom="ea",
        currency="USD",
        ordered_qty=50,
        ordered_cost=9.0,
        confirmed=at(2026, 6, 5),
        receipt_qty=50,
        paid_cost=9.0,
        received=at(2026, 6, 6),
        lot_code="LOT-A2",
        expiry=date(2026, 6, 20),
    )
    lot_b1 = _purchase(
        conn,
        w,
        supplier=w.sup3,
        **b,
        item=w.feed,
        uom="kg",
        currency="COP",
        ordered_qty=1000,
        ordered_cost=2000.0,
        confirmed=at(2026, 6, 4),
        receipt_qty=1000,
        paid_cost=2000.0,
        received=at(2026, 6, 5),
        lot_code="LOT-B1",
    )
    lot_a3 = _purchase(
        conn,
        w,
        supplier=w.sup3,
        **a,
        item=w.feed,
        uom="kg",
        currency="COP",
        ordered_qty=100,
        ordered_cost=2000.0,
        confirmed=at(2026, 6, 1, 8),
        receipt_qty=100,
        paid_cost=2000.0,
        received=at(2026, 6, 1),
        lot_code="LOT-A3",
    )
    _purchase(
        conn,
        w,
        supplier=w.sup1,
        **a,
        item=w.med,
        uom="ea",
        currency="USD",
        ordered_qty=999,
        ordered_cost=10.0,
        confirmed=at(2026, 6, 8),
        cancelled=at(2026, 6, 9),
    )
    assert None not in (lot_a0, lot_a1, lot_a2, lot_b1, lot_a3)
    _leg(
        conn,
        w,
        lot=lot_a1,
        item=w.med,
        bin_id=w.bin_a,
        kind="consumption",
        quantity=-40,
        uom="ea",
        when=at(2026, 6, 10),
    )
    _leg(
        conn,
        w,
        lot=lot_a1,
        item=w.med,
        bin_id=w.bin_a,
        kind="waste",
        quantity=-5,
        uom="ea",
        when=at(2026, 6, 12),
        reason="spill",
    )
    _leg(
        conn,
        w,
        lot=lot_b1,
        item=w.feed,
        bin_id=w.bin_b,
        kind="consumption",
        quantity=-900,
        uom="kg",
        when=at(2026, 6, 20),
    )
    _leg(
        conn,
        w,
        lot=lot_a3,
        item=w.feed,
        bin_id=w.bin_a,
        kind="consumption",
        quantity=-100,
        uom="kg",
        when=at(2026, 6, 25),
    )


def _user(conn: Connection, w: World, local: str, grants: tuple[tuple[str, uuid.UUID], ...]) -> None:
    user = uuid.uuid4()
    w.users[local] = user
    _exec(
        conn,
        "INSERT INTO app_user (tenant_id, id, email, admin_label, display_name, display_name_provisional, "
        "password_hash) VALUES (:t,:i,:e,:e,:e,false,:h)",
        t=w.tenant_id,
        i=user,
        e=f"{local}@{w.slug}.test",
        h=_HASH,
    )
    for role, site in grants:
        _exec(
            conn,
            "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t,:u,:r,:s)",
            t=w.tenant_id,
            u=user,
            r=w.roles[role],
            s=site,
        )


def build_world(engine: Engine, *, slug: str, compliance: bool = True) -> World:
    """Create the tenant, roles, locations, catalog, flows, and users described above."""
    w = World(tenant_id=uuid.uuid4(), slug=slug)
    with engine.begin() as conn:
        _exec(
            conn,
            "INSERT INTO tenant (id, name, slug, is_active, compliance_module_enabled) VALUES (:i,:s,:s,true,:c)",
            i=w.tenant_id,
            s=slug,
            c=compliance,
        )
        for code in ROLE_CODES:
            w.roles[code] = uuid.uuid4()
            _exec(
                conn,
                "INSERT INTO role (tenant_id, id, code, name) VALUES (:t,:i,:c,:c)",
                t=w.tenant_id,
                i=w.roles[code],
                c=code,
            )
        # A custom role that can see Insights but not money.
        _exec(
            conn,
            "INSERT INTO role_permission (tenant_id, role_id, permission_code) VALUES (:t,:r,'insights.view')",
            t=w.tenant_id,
            r=w.roles["viewer_nocost"],
        )
        _location(conn, w)
        _catalog(conn, w)
        _flows(conn, w)
        _user(conn, w, "admin", (("tenant_admin", w.site_a),))
        _user(conn, w, "director-all", (("director", w.site_a), ("director", w.site_b)))
        _user(conn, w, "director-a", (("director", w.site_a),))
        _user(conn, w, "viewer", (("viewer_nocost", w.site_a), ("viewer_nocost", w.site_b)))
        _user(conn, w, "manager-a", (("inventory_manager", w.site_a),))
        _user(conn, w, "nobody", ())
    return w
