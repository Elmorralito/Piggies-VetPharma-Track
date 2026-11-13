"""Deterministic Phase 6 stories. Every figure below is hand-checked for 1–30 June 2026.

Read as of 30 June 2026, 15:00 UTC. North is America/Bogota, South is America/Mexico_City.
Each site has two barns and one production stage (NURSERY, FINISH).

June receipts
  PPV   North  SLOW  USD  100 @ 10.60 ordered 10.00   confirmed 1 Jun, received 15 Jun
        stock-policy lead time 7 days, so the 14 days elapsed are 2× policy
        price variance (10.60 − 10.00) × 100 = 60, which is 6%
  MIX   North        USD    5 @ 4.00  and  COP  5 @ 8000     same product, two currencies
  MEDX  South barn 2 USD    2 @ 5.00 × 3 lots, expiry +20, +45, and +80 days (medical)
  WASTE South barn 2 USD   10 @ 3.00, then waste 4 `cold_chain_break` and 2 `damaged`
  FRESH North        USD   20 @ 0     received 2 Jun (opens the tracking row; adds no money)

June received spend: USD 1140 (1060 + 20 + 30 + 30), COP 40000.
June waste: USD 18, two movements.

Cover uses the last 30 days of consumption only.
  EXCESS   on hand 960 @ 1, June use 10 → 2880 days, excess quantity 930, value USD 930
  RISK     on hand 4 @ 2, June use 10 → 12 days (below the 14-day minimum)
  STOCKOUT on hand 0, June use 10 → out of stock while still used
June consumed cost: USD 40 (10×1 + 10×2 + 10×1).

Balance, monthly grain, as of 30 June. Lookback 3, tenant band ±25%.
  HOT   Mar–May 100, June 400 → above
  COLD  Feb–Apr 100, May 10, June 70 → below in the closed period, within now
  FRESH first movement 2 Jun → insufficient history
  BAND  Mar–May 100, June 120, item override ±10% → above, provenance `item`

Panel counts at that instant: 2 above (HOT, BAND), 1 below (COLD, closed period),
5 without a baseline (FRESH, PPV, MIX, MEDX, WASTE).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from support.insights_world import _HASH as PASSWORD_HASH

AS_OF = datetime(2026, 6, 30, 15, 0, tzinfo=UTC)
AS_OF_PARAM = "2026-06-30T15:00:00Z"
RANGE = {"from": "2026-06-01", "to": "2026-06-30", "as_of": AS_OF_PARAM}

RECEIVED = {"USD": Decimal("1140"), "COP": Decimal("40000")}
CONSUMED = {"USD": Decimal("40")}
CONSUMED_PREVIOUS = {"USD": Decimal("40")}
WASTE = {"USD": Decimal("18")}
EXCESS_VALUE = {"USD": Decimal("930")}
EXPIRING_FIRST_BUCKET = {"USD": Decimal("10")}
RESTRICTED_RECEIVED = {"USD": Decimal("30")}
PPV_VARIANCE = Decimal("60")
PPV_ORDERED = Decimal("1000")
PPV_PCT = Decimal("6")
LEAD_TIME_DAYS = Decimal("14")
POLICY_LEAD_TIME_DAYS = Decimal("7")


def at(year: int, month: int, day: int, hour: int = 15) -> datetime:
    """15:00 UTC stays on the same calendar day in Bogota and Mexico City."""
    return datetime(year, month, day, hour, tzinfo=UTC)


@dataclass
class Stories:  # pylint: disable=too-many-instance-attributes
    """Ids and logins for one story tenant."""

    tenant_id: uuid.UUID
    slug: str
    roles: dict[str, uuid.UUID] = field(default_factory=dict)
    users: dict[str, uuid.UUID] = field(default_factory=dict)
    band_item: uuid.UUID = field(default_factory=uuid.uuid4)
    south_barn_2: uuid.UUID = field(default_factory=uuid.uuid4)


def _exec(conn: Connection, sql: str, **params: object) -> None:
    conn.execute(text(sql), params)


def _bin(conn: Connection, tenant: uuid.UUID, site: uuid.UUID, code: str) -> tuple[uuid.UUID, uuid.UUID]:
    barn, pen, bin_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    _exec(
        conn,
        "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t,:i,:s,:c,:n)",
        t=tenant,
        i=barn,
        s=site,
        c=code,
        n=f"Barn {code}",
    )
    _exec(
        conn,
        "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t,:i,:b,:c,:n)",
        t=tenant,
        i=pen,
        b=barn,
        c=f"{code}-P",
        n="Pen",
    )
    _exec(
        conn,
        "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t,:i,:p,:c,:n)",
        t=tenant,
        i=bin_id,
        p=pen,
        c=f"{code}-BIN",
        n="Bin",
    )
    return barn, bin_id


def _site(
    conn: Connection, tenant: uuid.UUID, *, code: str, timezone: str, stage: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    site = uuid.uuid4()
    _exec(
        conn,
        "INSERT INTO site (tenant_id, id, code, name, timezone, production_stage_id) VALUES (:t,:i,:c,:n,:z,:s)",
        t=tenant,
        i=site,
        c=code,
        n=code.title(),
        z=timezone,
        s=stage,
    )
    _, bin_1 = _bin(conn, tenant, site, f"{code}-1")
    barn_2, bin_2 = _bin(conn, tenant, site, f"{code}-2")
    return site, bin_1, barn_2, bin_2


def _item(
    conn: Connection,
    tenant: uuid.UUID,
    *,
    code: str,
    item_class: str,
    uom: str,
) -> uuid.UUID:
    item, ref = uuid.uuid4(), uuid.uuid4()
    _exec(
        conn,
        "INSERT INTO reference_product (tenant_id, id, code, name, item_class, base_uom, is_active) "
        "VALUES (:t,:i,:c,:n,:cls,:u,true)",
        t=tenant,
        i=ref,
        c=f"REF-{code}",
        n=code,
        cls=item_class,
        u=uom,
    )
    _exec(
        conn,
        "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom, is_active, "
        "reference_product_id) VALUES (:t,:i,:c,:n,:cls,:u,true,:r)",
        t=tenant,
        i=item,
        c=code,
        n=code,
        cls=item_class,
        u=uom,
        r=ref,
    )
    if item_class == "feed_ingredient":
        _exec(
            conn,
            "INSERT INTO feed_ingredient (tenant_id, id, item_class) VALUES (:t,:i,'feed_ingredient')",
            t=tenant,
            i=item,
        )
    if item_class == "medical_product":
        _exec(
            conn,
            "INSERT INTO medical_product (tenant_id, id, item_class, requires_vfd, withdrawal_days, "
            "storage_condition) VALUES (:t,:i,'medical_product',false,0,'ambient')",
            t=tenant,
            i=item,
        )
    return item


def _supplier(conn: Connection, tenant: uuid.UUID, code: str) -> uuid.UUID:
    supplier = uuid.uuid4()
    _exec(
        conn,
        "INSERT INTO supplier (tenant_id, id, code, name, is_active) VALUES (:t,:i,:c,:n,true)",
        t=tenant,
        i=supplier,
        c=code,
        n=code,
    )
    return supplier


def _purchase(  # pylint: disable=too-many-arguments,too-many-locals
    conn: Connection,
    tenant: uuid.UUID,
    *,
    supplier: uuid.UUID,
    site: uuid.UUID,
    bin_id: uuid.UUID,
    item: uuid.UUID,
    uom: str,
    currency: str,
    ordered_qty: int,
    ordered_cost: Decimal,
    confirmed: datetime,
    receipt_qty: int,
    paid_cost: Decimal,
    received: datetime,
    lot_code: str,
    expiry: date | None = None,
) -> uuid.UUID:
    po, line, lot, receipt = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    _exec(
        conn,
        "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number, confirmed_at) "
        "VALUES (:t,:i,:s,:d,:n,:c)",
        t=tenant,
        i=po,
        s=supplier,
        d=site,
        n=f"PO-{lot_code}",
        c=confirmed,
    )
    _exec(
        conn,
        "INSERT INTO purchase_order_line (tenant_id, id, purchase_order_id, line_number, item_id, "
        "qty_ordered, qty_uom, unit_cost, currency) VALUES (:t,:i,:p,1,:it,:q,:u,:c,:cur)",
        t=tenant,
        i=line,
        p=po,
        it=item,
        q=ordered_qty,
        u=uom,
        c=ordered_cost,
        cur=currency,
    )
    _exec(
        conn,
        "INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, purchase_order_line_id, lot_code, "
        "expiry_date, received_at) VALUES (:t,:i,:it,:b,:l,:c,:e,:r)",
        t=tenant,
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
        t=tenant,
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
        t=tenant,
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


def _consume(
    conn: Connection,
    tenant: uuid.UUID,
    *,
    lot: uuid.UUID,
    item: uuid.UUID,
    bin_id: uuid.UUID,
    quantity: int,
    uom: str,
    when: datetime,
    reason: str | None = None,
    kind: str = "consumption",
) -> None:
    _exec(
        conn,
        "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, "
        "quantity_uom, occurred_at, reason_code) VALUES (:t,:i,:it,:b,:lot,:k,:q,:u,:w,:r)",
        t=tenant,
        i=uuid.uuid4(),
        it=item,
        b=bin_id,
        lot=lot,
        k=kind,
        q=-quantity,
        u=uom,
        w=when,
        r=reason,
    )


def _monthly(
    conn: Connection,
    tenant: uuid.UUID,
    *,
    supplier: uuid.UUID,
    site: uuid.UUID,
    bin_id: uuid.UUID,
    item: uuid.UUID,
    code: str,
    cost: Decimal,
    opening: int,
    months: tuple[tuple[int, int, int], ...],
) -> None:
    """One January receipt, then a consumption on the 15th of each (year, month, qty)."""
    lot = _purchase(
        conn,
        tenant,
        supplier=supplier,
        site=site,
        bin_id=bin_id,
        item=item,
        uom="ea",
        currency="USD",
        ordered_qty=opening,
        ordered_cost=cost,
        confirmed=at(2026, 1, 2),
        receipt_qty=opening,
        paid_cost=cost,
        received=at(2026, 1, 10),
        lot_code=f"OPEN-{code}",
    )
    for year, month, qty in months:
        _consume(
            conn,
            tenant,
            lot=lot,
            item=item,
            bin_id=bin_id,
            quantity=qty,
            uom="ea",
            when=at(year, month, 15),
        )


def _user(conn: Connection, stories: Stories, local: str, grants: tuple[tuple[str, uuid.UUID], ...]) -> None:
    user = uuid.uuid4()
    stories.users[local] = user
    _exec(
        conn,
        "INSERT INTO app_user (tenant_id, id, email, admin_label, display_name, display_name_provisional, "
        "password_hash) VALUES (:t,:i,:e,:e,:e,false,:h)",
        t=stories.tenant_id,
        i=user,
        e=f"{local}@{stories.slug}.test",
        h=PASSWORD_HASH,
    )
    for role, site in grants:
        _exec(
            conn,
            "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t,:u,:r,:s)",
            t=stories.tenant_id,
            u=user,
            r=stories.roles[role],
            s=site,
        )


def _scope(conn: Connection, stories: Stories, local: str, mode: str) -> None:
    _exec(
        conn,
        "INSERT INTO insights_user_scope (tenant_id, user_id, mode) VALUES (:t,:u,:m)",
        t=stories.tenant_id,
        u=stories.users[local],
        m=mode,
    )


def build_stories(engine: Engine, *, slug: str) -> Stories:
    """Create the tenant described in the module docstring. ``slug`` must be new."""
    stories = Stories(tenant_id=uuid.uuid4(), slug=slug)
    with engine.begin() as conn:
        _exec(
            conn,
            "INSERT INTO tenant (id, name, slug, is_active, compliance_module_enabled) VALUES (:i,:s,:s,true,true)",
            i=stories.tenant_id,
            s=slug,
        )
        for code in ("tenant_admin", "director"):
            stories.roles[code] = uuid.uuid4()
            _exec(
                conn,
                "INSERT INTO role (tenant_id, id, code, name) VALUES (:t,:i,:c,:c)",
                t=stories.tenant_id,
                i=stories.roles[code],
                c=code,
            )
        nursery, finish = uuid.uuid4(), uuid.uuid4()
        for stage, code, name in ((nursery, "NURSERY", "Nursery"), (finish, "FINISH", "Finish")):
            _exec(
                conn,
                "INSERT INTO production_stage (tenant_id, id, code, name) VALUES (:t,:i,:c,:n)",
                t=stories.tenant_id,
                i=stage,
                c=code,
                n=name,
            )
        north, north_bin, _, _ = _site(conn, stories.tenant_id, code="NORTH", timezone="America/Bogota", stage=nursery)
        _south, _south_bin, south_barn_2, south_bin_2 = _site(
            conn, stories.tenant_id, code="SOUTH", timezone="America/Mexico_City", stage=finish
        )
        stories.south_barn_2 = south_barn_2
        fast = _supplier(conn, stories.tenant_id, "FAST")
        slow = _supplier(conn, stories.tenant_id, "SLOW")
        tenant = stories.tenant_id

        excess = _item(conn, tenant, code="EXCESS", item_class="supply", uom="ea")
        risk = _item(conn, tenant, code="RISK", item_class="supply", uom="ea")
        stockout = _item(conn, tenant, code="STOCKOUT", item_class="supply", uom="ea")
        hot = _item(conn, tenant, code="HOT", item_class="supply", uom="ea")
        cold = _item(conn, tenant, code="COLD", item_class="supply", uom="ea")
        fresh = _item(conn, tenant, code="FRESH", item_class="supply", uom="ea")
        band = _item(conn, tenant, code="BAND", item_class="supply", uom="ea")
        stories.band_item = band
        ppv = _item(conn, tenant, code="PPV", item_class="supply", uom="ea")
        mix = _item(conn, tenant, code="MIX", item_class="supply", uom="ea")
        medx = _item(conn, tenant, code="MEDX", item_class="medical_product", uom="ea")
        waste = _item(conn, tenant, code="WASTE", item_class="supply", uom="ea")

        _monthly(
            conn,
            tenant,
            supplier=fast,
            site=north,
            bin_id=north_bin,
            item=excess,
            code="EXCESS",
            cost=Decimal("1"),
            opening=1000,
            months=((2026, 3, 10), (2026, 4, 10), (2026, 5, 10), (2026, 6, 10)),
        )
        _monthly(
            conn,
            tenant,
            supplier=fast,
            site=_south,
            bin_id=_south_bin,
            item=risk,
            code="RISK",
            cost=Decimal("2"),
            opening=44,
            months=((2026, 3, 10), (2026, 4, 10), (2026, 5, 10), (2026, 6, 10)),
        )
        _monthly(
            conn,
            tenant,
            supplier=fast,
            site=north,
            bin_id=north_bin,
            item=stockout,
            code="STOCKOUT",
            cost=Decimal("1"),
            opening=40,
            months=((2026, 3, 10), (2026, 4, 10), (2026, 5, 10), (2026, 6, 10)),
        )
        _monthly(
            conn,
            tenant,
            supplier=fast,
            site=north,
            bin_id=north_bin,
            item=hot,
            code="HOT",
            cost=Decimal("0"),
            opening=1100,
            months=((2026, 3, 100), (2026, 4, 100), (2026, 5, 100), (2026, 6, 400)),
        )
        _monthly(
            conn,
            tenant,
            supplier=fast,
            site=north,
            bin_id=north_bin,
            item=cold,
            code="COLD",
            cost=Decimal("0"),
            opening=450,
            months=((2026, 2, 100), (2026, 3, 100), (2026, 4, 100), (2026, 5, 10), (2026, 6, 70)),
        )
        _monthly(
            conn,
            tenant,
            supplier=fast,
            site=north,
            bin_id=north_bin,
            item=band,
            code="BAND",
            cost=Decimal("0"),
            opening=540,
            months=((2026, 3, 100), (2026, 4, 100), (2026, 5, 100), (2026, 6, 120)),
        )
        _purchase(
            conn,
            tenant,
            supplier=fast,
            site=north,
            bin_id=north_bin,
            item=fresh,
            uom="ea",
            currency="USD",
            ordered_qty=20,
            ordered_cost=Decimal("0"),
            confirmed=at(2026, 6, 2),
            receipt_qty=20,
            paid_cost=Decimal("0"),
            received=at(2026, 6, 2),
            lot_code="OPEN-FRESH",
        )
        fresh_lot = conn.execute(
            text("SELECT id FROM inventory_lot WHERE tenant_id = :t AND lot_code = 'OPEN-FRESH'"),
            {"t": tenant},
        ).scalar_one()
        _consume(conn, tenant, lot=fresh_lot, item=fresh, bin_id=north_bin, quantity=10, uom="ea", when=at(2026, 6, 2))
        _purchase(
            conn,
            tenant,
            supplier=slow,
            site=north,
            bin_id=north_bin,
            item=ppv,
            uom="ea",
            currency="USD",
            ordered_qty=100,
            ordered_cost=Decimal("10.00"),
            confirmed=at(2026, 6, 1),
            receipt_qty=100,
            paid_cost=Decimal("10.60"),
            received=at(2026, 6, 15),
            lot_code="LOT-PPV",
        )
        _exec(
            conn,
            "INSERT INTO stock_policy (tenant_id, id, item_id, bin_id, average_daily_demand, lead_time_days, "
            "safety_stock, quantity_uom) VALUES (:t,:i,:item,:b,1,7,0,'ea')",
            t=tenant,
            i=uuid.uuid4(),
            item=ppv,
            b=north_bin,
        )
        for currency, qty, cost, lot_code in (
            ("USD", 5, Decimal("4"), "LOT-MIX-USD"),
            ("COP", 5, Decimal("8000"), "LOT-MIX-COP"),
        ):
            _purchase(
                conn,
                tenant,
                supplier=fast,
                site=north,
                bin_id=north_bin,
                item=mix,
                uom="ea",
                currency=currency,
                ordered_qty=qty,
                ordered_cost=cost,
                confirmed=at(2026, 6, 9),
                receipt_qty=qty,
                paid_cost=cost,
                received=at(2026, 6, 10),
                lot_code=lot_code,
            )
        for days, lot_code in ((20, "LOT-MED-20"), (45, "LOT-MED-45"), (80, "LOT-MED-80")):
            _purchase(
                conn,
                tenant,
                supplier=fast,
                site=_south,
                bin_id=south_bin_2,
                item=medx,
                uom="ea",
                currency="USD",
                ordered_qty=2,
                ordered_cost=Decimal("5"),
                confirmed=at(2026, 6, 4),
                receipt_qty=2,
                paid_cost=Decimal("5"),
                received=at(2026, 6, 5),
                lot_code=lot_code,
                expiry=date(2026, 6, 30) + timedelta(days=days),
            )
        waste_lot = _purchase(
            conn,
            tenant,
            supplier=fast,
            site=_south,
            bin_id=south_bin_2,
            item=waste,
            uom="ea",
            currency="USD",
            ordered_qty=10,
            ordered_cost=Decimal("3"),
            confirmed=at(2026, 6, 2),
            receipt_qty=10,
            paid_cost=Decimal("3"),
            received=at(2026, 6, 2),
            lot_code="LOT-WASTE",
        )
        _consume(
            conn,
            tenant,
            lot=waste_lot,
            item=waste,
            bin_id=south_bin_2,
            quantity=4,
            uom="ea",
            when=at(2026, 6, 12),
            reason="cold_chain_break",
            kind="waste",
        )
        _consume(
            conn,
            tenant,
            lot=waste_lot,
            item=waste,
            bin_id=south_bin_2,
            quantity=2,
            uom="ea",
            when=at(2026, 6, 13),
            reason="damaged",
            kind="waste",
        )
        _exec(
            conn,
            "INSERT INTO configuration_override (tenant_id, id, setting_key, scope_kind, scope_value, value) "
            "VALUES (:t,:i,'tracking_tolerance_value','item',:item,CAST(:v AS jsonb))",
            t=tenant,
            i=uuid.uuid4(),
            item=str(band),
            v=json.dumps(10),
        )
        _user(conn, stories, "director-tenant", (("director", north),))
        _user(conn, stories, "restricted", (("director", north), ("director", _south)))
        _scope(conn, stories, "director-tenant", "tenant")
        _scope(conn, stories, "restricted", "restricted")
        for dimension, value in (("barn", str(south_barn_2)), ("item_class", "medical_product")):
            _exec(
                conn,
                "INSERT INTO insights_scope_rule (tenant_id, id, user_id, dimension, value) VALUES (:t,:i,:u,:d,:v)",
                t=tenant,
                i=uuid.uuid4(),
                u=stories.users["restricted"],
                d=dimension,
                v=value,
            )
    return stories
