"""The stock-balance read only returns sites the caller's live grants reach."""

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
    auth_client,
    auth_settings,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DIRECTOR,
    ROLE_DISPATCH,
    ROLE_TENANT_ADMIN,
    ROLE_VETERINARIAN,
)
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from support.http_headers import bearer_headers

PASSWORD = "s3cret-password"
_HASH = Argon2PasswordHasher().hash(PASSWORD)
_ROLE_NAMES = (ROLE_TENANT_ADMIN, ROLE_DISPATCH, ROLE_APPROVER, ROLE_VETERINARIAN, ROLE_DIRECTOR)


def _insert_site_with_stock(conn: Connection, *, tenant_id: uuid.UUID, item_id: uuid.UUID, code: str) -> uuid.UUID:
    """One site, one bin, one lot, and a consumption movement this month."""
    site_id, barn, pen, bin_id, lot = (uuid.uuid4() for _ in range(5))
    params = {"t": tenant_id, "site": site_id, "barn": barn, "pen": pen, "bin": bin_id, "lot": lot, "item": item_id}
    for statement in (
        "INSERT INTO site (tenant_id, id, code, name, timezone) VALUES (:t, :site, '"
        + code
        + "', '"
        + code
        + "', 'UTC')",
        "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :barn, :site, 'B', 'B')",
        "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :pen, :barn, 'P', 'P')",
        "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :bin, :pen, 'BIN', 'BIN')",
        "INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, lot_code, received_at) "
        "VALUES (:t, :lot, :item, :bin, 'LOT-" + code + "', now() - interval '90 days')",
    ):
        conn.execute(text(statement), params)
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, quantity_uom, occurred_at
            ) VALUES (:t, :id, :item, :bin, :lot, 'consumption', -5, 'ea', :at)
            """
        ),
        {**params, "id": uuid.uuid4(), "at": datetime.now(tz=UTC) - timedelta(seconds=1)},
    )
    return site_id


def _insert_user(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    roles: dict[str, uuid.UUID],
    email: str,
    role_code: str,
    site_id: uuid.UUID,
) -> None:
    user_id = uuid.uuid4()
    conn.execute(
        text(
            """
            INSERT INTO app_user (
                tenant_id, id, email, admin_label, display_name, display_name_provisional, password_hash
            ) VALUES (:t, :id, :email, :email, :email, false, :hash)
            """
        ),
        {"t": tenant_id, "id": user_id, "email": email, "hash": _HASH},
    )
    conn.execute(
        text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
        {"t": tenant_id, "u": user_id, "r": roles[role_code], "s": site_id},
    )


def _seed(engine: Engine, *, slug: str) -> dict[str, uuid.UUID]:
    """Two sites A and B with stock, plus users holding different roles."""
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :slug, :slug, true)"),
            {"id": tenant_id, "slug": slug},
        )
        roles = {name: uuid.uuid4() for name in _ROLE_NAMES}
        for name, role_id in roles.items():
            conn.execute(
                text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :code)"),
                {"t": tenant_id, "id": role_id, "code": name},
            )
        item_id = uuid.uuid4()
        conn.execute(
            text(
                "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom) "
                "VALUES (:t, :id, 'FEED', 'FEED', :cls, 'ea')"
            ),
            {"t": tenant_id, "id": item_id, "cls": ITEM_CLASS_SUPPLY},
        )
        site_a = _insert_site_with_stock(conn, tenant_id=tenant_id, item_id=item_id, code="SITE-A")
        site_b = _insert_site_with_stock(conn, tenant_id=tenant_id, item_id=item_id, code="SITE-B")
        for local, role_code, site in (
            ("admin", ROLE_TENANT_ADMIN, site_a),
            ("manager-a", ROLE_DISPATCH, site_a),
            ("approver-a", ROLE_APPROVER, site_a),
            ("vet-a", ROLE_VETERINARIAN, site_a),
            ("director-b", ROLE_DIRECTOR, site_b),
        ):
            _insert_user(
                conn,
                tenant_id=tenant_id,
                roles=roles,
                email=f"{local}@{slug}.test",
                role_code=role_code,
                site_id=site,
            )
    return {"tenant_id": tenant_id, "site_a": site_a, "site_b": site_b}


def _get(client: TestClient, slug: str, local: str, query: str = "") -> tuple[int, dict[str, object]]:
    token = _login(client, tenant_slug=slug, email=f"{local}@{slug}.test", password=PASSWORD)
    response = client.get(f"/api/v1/consumption-tracking{query}", headers=bearer_headers(token))
    return response.status_code, response.json()


def _sites(body: dict[str, object]) -> set[str]:
    return {row["site_code"] for row in body["items"]}  # type: ignore[index,union-attr]


def _place_ids(engine: Engine, site_id: uuid.UUID) -> dict[str, uuid.UUID]:
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT barn.id AS barn, bin.id AS bin, inventory_lot.item_id AS item FROM barn "
                "JOIN pen ON pen.barn_id = barn.id JOIN bin ON bin.pen_id = pen.id "
                "JOIN inventory_lot ON inventory_lot.bin_id = bin.id WHERE barn.site_id = :s"
            ),
            {"s": site_id},
        ).one()
    return {"barn": row.barn, "bin": row.bin, "item": row.item}


def _restrict(engine: Engine, *, tenant_id: uuid.UUID, slug: str, local: str, rules: list[tuple[str, str]]) -> None:
    with engine.begin() as conn:
        user = conn.execute(text("SELECT id FROM app_user WHERE email = :e"), {"e": f"{local}@{slug}.test"}).scalar()
        conn.execute(
            text("INSERT INTO insights_user_scope (tenant_id, user_id, mode) VALUES (:t, :u, 'restricted')"),
            {"t": tenant_id, "u": user},
        )
        for dimension, value in rules:
            conn.execute(
                text(
                    "INSERT INTO insights_scope_rule (tenant_id, id, user_id, dimension, value) "
                    "VALUES (:t, :id, :u, :d, :v)"
                ),
                {"t": tenant_id, "id": uuid.uuid4(), "u": user, "d": dimension, "v": value},
            )


def _put_setting(client: TestClient, slug: str, body: dict[str, object]) -> None:
    token = _login(client, tenant_slug=slug, email=f"admin@{slug}.test", password=PASSWORD)
    response = client.put(
        "/api/v1/insights/settings/overrides",
        json=body,
        headers=bearer_headers(token, idempotency_key=str(uuid.uuid4())),
    )
    assert response.status_code == 200, response.json()


def _row(body: dict[str, object], site_code: str) -> dict[str, Any]:
    return next(row for row in body["items"] if row["site_code"] == site_code)  # type: ignore[union-attr,index]


def test_each_role_reads_only_the_sites_its_grants_reach_and_tenants_never_mix(
    auth_client: TestClient,  # noqa: F811
    db_engine: Engine,
) -> None:
    world = _seed(db_engine, slug="scope")
    _seed(db_engine, slug="scopeother")
    site_a, site_b = world["site_a"], world["site_b"]

    for slug in ("scope", "scopeother"):  # identical data in two tenants changes nothing
        status, admin = _get(auth_client, slug, "admin")
        assert status == 200
        assert _sites(admin) == {"SITE-A", "SITE-B"}
        assert len(admin["items"]) == 2  # type: ignore[arg-type]

    status, manager = _get(auth_client, "scope", "manager-a")
    assert (status, _sites(manager)) == (200, {"SITE-A"})
    assert Decimal(manager["items"][0]["consumed"]["current"]) == Decimal(5)  # type: ignore[index]
    status, approver = _get(auth_client, "scope", "approver-a")
    assert (status, _sites(approver)) == (200, {"SITE-A"})  # #146: single-site approver, not every site
    status, director = _get(auth_client, "scope", "director-b")
    assert (status, _sites(director)) == (200, {"SITE-B"})
    status, vet = _get(auth_client, "scope", "vet-a")  # no balance access: nothing, not every site
    assert (status, vet["items"]) == (200, [])

    for path in ("", "/summary"):  # the list and the summary refuse the same things
        for local in ("manager-a", "approver-a"):
            status, body = _get(auth_client, "scope", local, f"{path}?site_id={site_b}")
            assert status == 403, (local, path)
            assert body["error"]["details"]["site_id"] == str(site_b)  # type: ignore[index]
            status, _ = _get(auth_client, "scope", local, f"{path}?site_id={site_a}")
            assert status == 200, (local, path)
    status, summary = _get(auth_client, "scope", "vet-a", "/summary")
    assert (status, summary["rows"]) == (200, 0)
    assert auth_client.get("/api/v1/consumption-tracking/summary").status_code == 401

    status, narrowed = _get(auth_client, "scope", "admin", f"?site_id={site_b}")  # a filter narrows an admin too
    assert (status, _sites(narrowed)) == (200, {"SITE-B"})


def test_barn_grain_names_the_barn_and_leaves_orders_out(auth_client: TestClient, db_engine: Engine) -> None:  # noqa: F811
    world = _seed(db_engine, slug="grainbarn")
    status, body = _get(auth_client, "grainbarn", "admin", "?grain=barn")
    assert status == 200
    assert body["grain"] == "barn"
    assert body["notes"] == ["purchase_orders_are_site_grain"]
    row = _row(body, "SITE-A")
    assert (row["barn_id"], row["barn_code"], row["ordered"]) == (
        str(_place_ids(db_engine, world["site_a"])["barn"]),
        "B",
        None,
    )
    assert Decimal(row["consumed"]["current"]) == Decimal(5)

    status, sited = _get(auth_client, "grainbarn", "admin")
    assert sited["grain"] == "site"
    assert _row(sited, "SITE-A")["ordered"] is not None
    assert _row(sited, "SITE-A")["barn_id"] is None

    barn_b = _place_ids(db_engine, world["site_b"])["barn"]
    status, one_barn = _get(auth_client, "grainbarn", "admin", f"?grain=barn&barn_id={barn_b}")
    assert (status, _sites(one_barn)) == (200, {"SITE-B"})
    assert _get(auth_client, "grainbarn", "admin", "?grain=pen")[0] == 422


def test_per_scope_settings_and_insights_rules_shape_the_tracker(auth_client: TestClient, db_engine: Engine) -> None:  # noqa: F811
    world = _seed(db_engine, slug="track")
    slug, site_a = "track", str(world["site_a"])
    _put_setting(
        auth_client,
        slug,
        {"key": "tracking_tolerance_value", "level": "site", "subject": site_a, "value": "50"},
    )
    _put_setting(
        auth_client,
        slug,
        {"key": "tracking_lookback_periods", "level": "item_class", "subject": "supply", "value": 6},
    )
    _put_setting(
        auth_client,
        slug,
        {"key": "tracking_metrics_alerting", "level": "site", "subject": site_a, "value": []},
    )
    status, body = _get(auth_client, slug, "admin")
    assert status == 200
    row_a, row_b = _row(body, "SITE-A"), _row(body, "SITE-B")
    band_a, band_b = row_a["band"], row_b["band"]
    assert (Decimal(band_a["tolerance_value"]), band_a["levels"]["tracking_tolerance_value"]) == (Decimal(50), "site")
    assert (Decimal(band_b["tolerance_value"]), band_b["levels"]["tracking_tolerance_value"]) == (Decimal(25), "tenant")
    assert (band_a["lookback_periods"], band_a["levels"]["tracking_lookback_periods"]) == (6, "item_class")
    assert Decimal(body["tolerance_value"]) == Decimal(25)  # the response header keeps the tenant window

    assert band_a["alerting_metrics"] == []  # silenced: shown, never alerting
    assert (row_a["consumed"]["alerting"], row_a["has_alert"]) == (False, False)
    assert row_b["consumed"]["alerting"] is True
    assert band_b["levels"]["tracking_metrics_alerting"] == "system"

    _restrict(  # the same stored rules as Insights narrow the tracker
        db_engine,
        tenant_id=world["tenant_id"],
        slug=slug,
        local="director-b",
        rules=[("item_class", "feed_ingredient")],
    )
    status, restricted = _get(auth_client, slug, "director-b")
    assert (status, restricted["items"]) == (200, [])  # the only item is a supply
    assert restricted["scope"]["mode"] == "restricted"  # type: ignore[index]
    _restrict(db_engine, tenant_id=world["tenant_id"], slug=slug, local="admin", rules=[("site", site_a)])
    status, admin = _get(auth_client, slug, "admin")
    assert (status, _sites(admin)) == (200, {"SITE-A"})
    status, summary = _get(auth_client, slug, "admin", "/summary")
    assert (status, summary["rows"]) == (200, 1)


def test_the_summary_counts_rows_stock_outs_and_drafts_within_scope(auth_client: TestClient, db_engine: Engine) -> None:  # noqa: F811
    world = _seed(db_engine, slug="tracksummary")
    status, body = _get(auth_client, "tracksummary", "admin", "/summary")
    assert status == 200
    assert (body["rows"], body["stock_outs"], body["replenishment_drafts"]) == (2, 2, 0)  # used, nothing received
    assert [m["metric"] for m in body["by_metric"]] == ["ordered", "received", "consumed"]
    assert body["insufficient_history"] == 2  # no earlier periods to build a band from

    place = _place_ids(db_engine, world["site_a"])
    with db_engine.begin() as conn:
        policy = conn.execute(
            text(
                "INSERT INTO stock_policy (tenant_id, item_id, bin_id, average_daily_demand, lead_time_days, "
                "safety_stock, quantity_uom) VALUES (:t, :i, :b, 1, 1, 1, 'ea') RETURNING id"
            ),
            {"t": world["tenant_id"], "i": place["item"], "b": place["bin"]},
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO replenishment_request (tenant_id, stock_policy_id, status, suggested_qty, quantity_uom) "
                "VALUES (:t, :p, 'draft', 10, 'ea')"
            ),
            {"t": world["tenant_id"], "p": policy},
        )
    assert _get(auth_client, "tracksummary", "admin", "/summary")[1]["replenishment_drafts"] == 1
    assert _get(auth_client, "tracksummary", "manager-a", "/summary")[1]["replenishment_drafts"] == 1
    assert _get(auth_client, "tracksummary", "director-b", "/summary")[1]["replenishment_drafts"] == 0
    _, narrowed = _get(auth_client, "tracksummary", "admin", f"/summary?site_id={world['site_b']}")
    assert (narrowed["rows"], narrowed["replenishment_drafts"]) == (1, 0)

    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE tenant SET replenishment_module_enabled = false WHERE id = :t"), {"t": world["tenant_id"]}
        )
    assert _get(auth_client, "tracksummary", "admin", "/summary")[1]["replenishment_drafts"] is None
