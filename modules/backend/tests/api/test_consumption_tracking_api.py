"""API tests for the consumption & purchase tracker over real ledger rows."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from api.test_tenant_settings_api import (  # noqa: F401  # pylint: disable=unused-import
    _login,
    _seed_admin,
    auth_client,
    auth_settings,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.consumption_tracking import (
    TRACKING_GRANULARITY_MONTH,
    period_start,
    shift_period,
)
from support.http_headers import bearer_headers

PASSWORD = "s3cret-password"


def _insert_txn(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    world: dict[str, uuid.UUID],
    item_id: uuid.UUID,
    movement_type: str,
    quantity: Decimal,
    occurred_at: datetime,
    bin_id: uuid.UUID | None = None,
) -> uuid.UUID:
    txn_id = uuid.uuid4()
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, occurred_at
            ) VALUES (
                :tenant_id, :id, :item_id, :bin_id, :lot_id, :movement_type,
                :quantity, 'ea', :occurred_at
            )
            """
        ),
        {
            "tenant_id": world["tenant_id"],
            "id": txn_id,
            "item_id": item_id,
            "bin_id": bin_id or world["bin_id"],
            "lot_id": world[f"lot_{item_id}"],
            "movement_type": movement_type,
            "quantity": quantity,
            "occurred_at": occurred_at,
        },
    )
    return txn_id


def _insert_bin(conn: Connection, *, tenant_id: uuid.UUID, site_id: uuid.UUID, code: str) -> uuid.UUID:
    ids = {
        "tenant_id": tenant_id,
        "site_id": site_id,
        "code": code,
        **{k: uuid.uuid4() for k in ("barn", "pen", "bin")},
    }
    for statement in (
        "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :barn, :site_id, :code, :code)",
        "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :pen, :barn, :code, :code)",
        "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :bin, :pen, :code, :code)",
    ):
        conn.execute(text(statement), ids)
    return ids["bin"]


def _complete_transfer(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    world: dict[str, uuid.UUID],
    item_id: uuid.UUID,
    source_bin_id: uuid.UUID,
    quantity: Decimal,
    occurred_at: datetime,
) -> None:
    common = {"world": world, "item_id": item_id, "occurred_at": occurred_at}
    outbound = _insert_txn(conn, movement_type="transfer_out", quantity=-quantity, bin_id=source_bin_id, **common)
    inbound = _insert_txn(conn, movement_type="transfer_in", quantity=quantity, **common)
    conn.execute(
        text(
            """
            INSERT INTO stock_transfer (
                tenant_id, id, status, item_id, lot_id, source_bin_id, destination_bin_id,
                quantity, quantity_uom, outbound_transaction_id, inbound_transaction_id,
                initiated_at, completed_at
            ) VALUES (
                :tenant_id, :id, 'completed', :item_id, :lot_id, :source_bin_id, :bin_id,
                :quantity, 'ea', :outbound, :inbound, :occurred_at, :occurred_at
            )
            """
        ),
        {
            "tenant_id": world["tenant_id"],
            "id": uuid.uuid4(),
            "item_id": item_id,
            "lot_id": world[f"lot_{item_id}"],
            "source_bin_id": source_bin_id,
            "bin_id": world["bin_id"],
            "quantity": quantity,
            "outbound": outbound,
            "inbound": inbound,
            "occurred_at": occurred_at,
        },
    )


def _seed_world(engine: Engine, *, slug: str, monthly: dict[str, tuple[int, int]]) -> dict[str, uuid.UUID]:
    """Seed items whose (history per month, current month) consumption is given by ``monthly``."""
    site_id = _seed_admin(engine, tenant_slug=slug, email=f"admin@{slug}.test", password=PASSWORD)
    now = datetime.now(tz=UTC)
    current_start = period_start(now.date(), TRACKING_GRANULARITY_MONTH)
    world: dict[str, uuid.UUID] = {"site_id": site_id}
    with engine.begin() as conn:
        world["tenant_id"] = conn.execute(text("SELECT id FROM tenant WHERE slug = :slug"), {"slug": slug}).scalar_one()
        ids = {name: uuid.uuid4() for name in ("barn_id", "pen_id", "bin_id")}
        world.update(ids)
        params = {"tenant_id": world["tenant_id"], "site_id": site_id, **ids}
        for statement in (
            "INSERT INTO barn (tenant_id, id, site_id, code, name) "
            "VALUES (:tenant_id, :barn_id, :site_id, 'B1', 'Barn')",
            "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :pen_id, :barn_id, 'P1', 'Pen')",
            "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :bin_id, :pen_id, 'BIN1', 'Bin')",
        ):
            conn.execute(text(statement), params)
        opening = datetime.combine(
            shift_period(current_start, TRACKING_GRANULARITY_MONTH, -5), datetime.min.time(), tzinfo=UTC
        )
        for code, (history_qty, current_qty) in monthly.items():
            item_id = uuid.uuid4()
            lot_id = uuid.uuid4()
            world[code] = item_id
            world[f"lot_{item_id}"] = lot_id
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
                    VALUES (:tenant_id, :id, :code, :code, :item_class, 'ea')
                    """
                ),
                {"tenant_id": world["tenant_id"], "id": item_id, "code": code, "item_class": ITEM_CLASS_SUPPLY},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, lot_code, received_at)
                    VALUES (:tenant_id, :id, :item_id, :bin_id, :lot_code, :received_at)
                    """
                ),
                {
                    "tenant_id": world["tenant_id"],
                    "id": lot_id,
                    "item_id": item_id,
                    "bin_id": world["bin_id"],
                    "lot_code": f"L-{code}",
                    "received_at": opening,
                },
            )
            _insert_txn(
                conn,
                world=world,
                item_id=item_id,
                movement_type="transfer_in",
                quantity=Decimal(10_000),
                occurred_at=opening,
            )
            for offset in (-3, -2, -1):
                month = shift_period(current_start, TRACKING_GRANULARITY_MONTH, offset)
                _insert_txn(
                    conn,
                    world=world,
                    item_id=item_id,
                    movement_type="consumption",
                    quantity=Decimal(-history_qty),
                    occurred_at=datetime.combine(month, datetime.min.time(), tzinfo=UTC) + timedelta(days=2, hours=12),
                )
            _insert_txn(
                conn,
                world=world,
                item_id=item_id,
                movement_type="consumption",
                quantity=Decimal(-current_qty),
                occurred_at=now - timedelta(seconds=1),
            )
    return world


def test_tracker_flags_consumption_above_rolling_baseline(auth_client: TestClient, db_engine: Engine) -> None:  # noqa: F811
    world = _seed_world(db_engine, slug="track", monthly={"HOT": (10, 100), "STEADY": (10, 10)})
    token = _login(auth_client, tenant_slug="track", email="admin@track.test", password=PASSWORD)
    headers = bearer_headers(token)

    got = auth_client.get("/api/v1/consumption-tracking", headers=headers)
    assert got.status_code == 200
    body = got.json()
    assert body["granularity"] == "month"
    assert body["lookback_periods"] == 3
    assert body["tolerance_mode"] == "percent"
    rows = {row["item_code"]: row for row in body["items"]}
    assert set(rows) == {"HOT", "STEADY"}
    hot = rows["HOT"]
    assert hot["has_alert"] is True
    assert hot["site_id"] == str(world["site_id"])
    assert Decimal(hot["consumed"]["current"]) == Decimal(100)
    assert Decimal(hot["consumed"]["baseline"]) == Decimal(10)
    assert Decimal(hot["consumed"]["upper"]) == Decimal("12.5")
    assert hot["consumed"]["status"] == "above"
    assert [Decimal(p["quantity"]) for p in hot["consumed"]["history"]] == [Decimal(10)] * 3
    assert hot["received"]["status"] == "within"
    assert Decimal(hot["ordered"]["current"]) == Decimal(0)
    assert Decimal(hot["received"]["current"]) == Decimal(0)
    assert rows["STEADY"]["consumed"]["status"] == "within"
    assert body["items"][0]["item_code"] == "HOT"

    alerts = auth_client.get("/api/v1/consumption-tracking?alerts_only=true", headers=headers)
    assert [row["item_code"] for row in alerts.json()["items"]] == ["HOT"]


def _post(client: TestClient, token: str, path: str, body: dict[str, object]) -> dict[str, Any]:
    response = client.post(path, headers=bearer_headers(token, idempotency_key=str(uuid.uuid4())), json=body)
    assert response.status_code in (200, 201), response.text
    return dict(response.json())


def _create_po(  # pylint: disable=too-many-arguments
    client: TestClient,
    token: str,
    *,
    world: dict[str, uuid.UUID],
    item_id: uuid.UUID,
    po_number: str,
    quantity: str,
    confirm: bool = True,
) -> dict[str, Any]:
    if "supplier_id" not in world:
        supplier = _post(client, token, "/api/v1/procurement/suppliers", {"code": "SUP1", "name": "Supplier"})
        world["supplier_id"] = uuid.UUID(supplier["id"])
    po = _post(
        client,
        token,
        "/api/v1/procurement/purchase-orders",
        {
            "supplier_id": str(world["supplier_id"]),
            "destination_site_id": str(world["site_id"]),
            "po_number": po_number,
            "lines": [
                {
                    "item_id": str(item_id),
                    "line_number": 1,
                    "qty_ordered": quantity,
                    "qty_uom": "ea",
                    "unit_cost": "2.00",
                    "currency": "USD",
                }
            ],
        },
    )
    if confirm:
        _post(
            client,
            token,
            f"/api/v1/procurement/purchase-orders/{po['id']}/confirm",
            {"confirmed_at": datetime.now(tz=UTC).isoformat()},
        )
    return po


def _receive_from_supplier(
    client: TestClient,
    token: str,
    *,
    world: dict[str, uuid.UUID],
    item_id: uuid.UUID,
    quantity: str,
) -> None:
    """Supplier → PO → confirm → receive-line, the only path that posts ``receipt`` rows."""
    po = _create_po(client, token, world=world, item_id=item_id, po_number="PO-RCV-1", quantity=quantity)
    _post(
        client,
        token,
        "/api/v1/procurement/receive-line",
        {
            "purchase_order_line_id": po["lines"][0]["line_id"],
            "bin_id": str(world["bin_id"]),
            "quantity": quantity,
            "qty_uom": "ea",
            "unit_cost": "2.00",
            "currency": "USD",
            "lot_code": "LOT-RCV-1",
        },
    )


def test_received_counts_supplier_receipts_and_cross_site_transfers_only(
    auth_client: TestClient,  # noqa: F811
    db_engine: Engine,
) -> None:
    world = _seed_world(db_engine, slug="trackrcv", monthly={"FEED": (10, 10)})
    item_id = world["FEED"]
    now = datetime.now(tz=UTC) - timedelta(seconds=1)
    with db_engine.begin() as conn:
        other_site = uuid.uuid4()
        conn.execute(
            text(
                "INSERT INTO site (tenant_id, id, code, name, timezone, is_active) "
                "VALUES (:tenant_id, :id, 'SITE2', 'Site Two', 'UTC', true)"
            ),
            {"tenant_id": world["tenant_id"], "id": other_site},
        )
        remote_bin = _insert_bin(conn, tenant_id=world["tenant_id"], site_id=other_site, code="REMOTE")
        local_bin = _insert_bin(conn, tenant_id=world["tenant_id"], site_id=world["site_id"], code="LOCAL2")
        common = {"world": world, "item_id": item_id, "occurred_at": now}
        _complete_transfer(conn, source_bin_id=remote_bin, quantity=Decimal(5), **common)
        _complete_transfer(conn, source_bin_id=local_bin, quantity=Decimal(3), **common)

    token = _login(auth_client, tenant_slug="trackrcv", email="admin@trackrcv.test", password=PASSWORD)
    _receive_from_supplier(auth_client, token, world=world, item_id=item_id, quantity="7")
    body = auth_client.get(
        "/api/v1/consumption-tracking",
        headers=bearer_headers(token),
        params={"site_id": str(world["site_id"])},
    ).json()
    (row,) = body["items"]
    assert Decimal(row["ordered"]["current"]) == Decimal(7)
    assert Decimal(row["received"]["current"]) == Decimal(12)
    assert Decimal(row["received_from_suppliers"]) == Decimal(7)
    assert Decimal(row["received_from_transfers"]) == Decimal(5)


def test_ordered_counts_only_confirmed_non_cancelled_purchase_orders(
    auth_client: TestClient,  # noqa: F811
    db_engine: Engine,
) -> None:
    world = _seed_world(db_engine, slug="trackpo", monthly={"FEED": (10, 10)})
    with db_engine.begin() as conn:
        vaccine = uuid.uuid4()
        conn.execute(
            text(
                "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom) "
                "VALUES (:tenant_id, :id, 'VAX', 'Vaccine', :item_class, 'ea')"
            ),
            {"tenant_id": world["tenant_id"], "id": vaccine, "item_class": ITEM_CLASS_SUPPLY},
        )
    token = _login(auth_client, tenant_slug="trackpo", email="admin@trackpo.test", password=PASSWORD)
    common = {"world": world, "item_id": world["FEED"]}
    _create_po(auth_client, token, po_number="PO-OK", quantity="4", **common)
    _create_po(auth_client, token, po_number="PO-DRAFT", quantity="50", confirm=False, **common)
    cancelled = _create_po(auth_client, token, po_number="PO-CXL", quantity="30", **common)
    _post(auth_client, token, f"/api/v1/procurement/purchase-orders/{cancelled['id']}/cancel", {})
    _create_po(auth_client, token, world=world, item_id=vaccine, po_number="PO-VAX", quantity="9")

    body = auth_client.get("/api/v1/consumption-tracking", headers=bearer_headers(token)).json()
    rows = {row["item_code"]: row for row in body["items"]}
    assert Decimal(rows["FEED"]["ordered"]["current"]) == Decimal(4)
    assert Decimal(rows["VAX"]["ordered"]["current"]) == Decimal(9)
    assert Decimal(rows["VAX"]["received"]["current"]) == Decimal(0)
    assert rows["VAX"]["ordered"]["status"] == "insufficient_history"


def test_tracker_respects_tenant_window_settings(auth_client: TestClient, db_engine: Engine) -> None:  # noqa: F811
    _seed_world(db_engine, slug="trackcfg", monthly={"HOT": (10, 100)})
    token = _login(auth_client, tenant_slug="trackcfg", email="admin@trackcfg.test", password=PASSWORD)

    settings = auth_client.get("/api/v1/tenant/settings", headers=bearer_headers(token)).json()
    assert settings["tracking_granularity"] == "month"
    assert settings["tracking_lookback_periods"] == 3
    assert settings["tracking_tolerance_mode"] == "percent"
    assert Decimal(settings["tracking_tolerance_value"]) == Decimal(25)

    patched = auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token),
        json={"tracking_tolerance_value": "1000", "tracking_lookback_periods": 2},
    )
    assert patched.status_code == 200
    assert patched.json()["tracking_lookback_periods"] == 2

    body = auth_client.get("/api/v1/consumption-tracking", headers=bearer_headers(token)).json()
    assert body["lookback_periods"] == 2
    hot = body["items"][0]
    assert len(hot["consumed"]["history"]) == 2
    assert hot["consumed"]["status"] == "within"

    invalid = auth_client.patch(
        "/api/v1/tenant/settings",
        headers=bearer_headers(token),
        json={"tracking_granularity": "day"},
    )
    assert invalid.status_code == 422
