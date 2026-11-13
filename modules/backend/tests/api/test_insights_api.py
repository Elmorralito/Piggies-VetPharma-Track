"""``/api/v1/insights`` end to end: who can read, over what horizon, and what the figures say.

Figures come from ``support.insights_world`` (June 2026, read as of 30 June).
"""

# ruff: noqa: F811
# pylint: disable=redefined-outer-name
from __future__ import annotations

import json
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from api.test_tenant_settings_api import (  # noqa: F401  # pylint: disable=unused-import
    _login,
    auth_client,
    auth_settings,
)
from support.http_headers import bearer_headers
from support.insights_world import AS_OF_PARAM, PASSWORD, World, _purchase, at, build_world

D = Decimal
RANGE = {"from": "2026-06-01", "to": "2026-06-30", "as_of": AS_OF_PARAM}


def _get(client: TestClient, world: World, local: str, path: str, **params: object) -> tuple[int, dict[str, Any]]:
    token = _login(client, tenant_slug=world.slug, email=f"{local}@{world.slug}.test", password=PASSWORD)
    response = client.get(f"/api/v1/insights/{path}", params={**RANGE, **params}, headers=bearer_headers(token))
    return response.status_code, response.json()


def _money(rows: list[dict[str, Any]] | None) -> dict[str, Decimal]:
    return {row["currency"]: D(row["amount"]) for row in rows or []}


def _overview_money(body: dict[str, Any], kpi: str) -> dict[str, Decimal]:
    return _money(body[kpi].get("money"))


def _feed_b(body: dict[str, Any]) -> dict[str, Any]:
    return next(r for r in body["rows"] if (r["place"]["item_code"], r["place"]["site_code"]) == ("FEED", "SITE-B"))


def test_permissions_gate_every_read_and_money_is_absent_not_zero_without_cost_view(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="insights-access")
    assert auth_client.get("/api/v1/insights/overview").status_code == 401

    for local in ("manager-a", "nobody"):  # no insights.view
        for path in ("overview", "stock", "waste", "purchasing", "expiry"):
            status, body = _get(auth_client, world, local, path)
            assert status == 403, (local, path)
            assert body["error"]["details"] == {"permission": "insights.view"}

    # insights.view without insights.cost.view: figures stay, money goes.
    status, body = _get(auth_client, world, "viewer", "overview")
    assert status == 200
    assert body["meta"]["cost_visible"] is False
    assert "money" not in body["received"]
    assert "money" not in body["consumed"]
    assert body["received"]["movements"] == 4  # June receipts
    assert "value" not in body["excess"]

    status, stock = _get(auth_client, world, "viewer", "stock")
    assert status == 200
    assert "inventory_value" not in stock
    assert stock["places"] > 0
    assert all("value" not in row for row in stock["rows"])

    status, body = _get(auth_client, world, "viewer", "purchasing")  # a read that is only about money
    assert (status, body["error"]["error_code"]) == (403, "INSIGHTS_COST_FORBIDDEN")


def test_purchase_comparisons_list_every_line_and_hide_money_without_cost_view(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="insights-compare")
    status, hidden = _get(auth_client, world, "viewer", "overview", limit=500)
    assert status == 200
    assert hidden["comparison_total"] == 4
    assert len(hidden["comparisons"]) == 4
    assert "purchase_line_comparison" in hidden["meta"]["notes"]
    assert all("ordered_unit_cost" not in row and "opportunity_value" not in row for row in hidden["comparisons"])
    med = next(row for row in hidden["comparisons"] if row["item_code"] == "MED" and row["supplier_code"] == "SUP1")
    assert med["overbuy"] is True
    assert med["over_cost"] is True
    assert D(med["consumed_qty"]) == D(40)

    status, shown = _get(auth_client, world, "director-all", "purchasing", limit=500)
    assert status == 200
    priced = next(row for row in shown["comparisons"] if row["item_code"] == "MED" and row["supplier_code"] == "SUP1")
    assert D(priced["ordered_unit_cost"]) == D(10)
    assert D(priced["received_unit_cost"]) == D(11)
    assert "renegotiate" in priced["opportunities"]
    assert "buy_less" in priced["opportunities"]
    assert _money(priced["opportunity_value"])["USD"] > 0


def test_purchase_comparisons_count_movements_and_flag_whether_each_line_was_consumed(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="insights-use-status")
    status, shown = _get(auth_client, world, "director-all", "purchasing", limit=500)
    assert status == 200
    assert "consumption_follows_receipts" not in shown["meta"]["notes"]
    allowed = {"consumed", "partial", "none", "pending"}
    assert all(row["use_status"] in allowed and row["movements"] >= 0 for row in shown["comparisons"])
    med = next(row for row in shown["comparisons"] if row["item_code"] == "MED" and row["supplier_code"] == "SUP1")
    assert med["movements"] > 0
    assert med["use_status"] in {"consumed", "partial"}
    assert D(med["consumed_qty"]) > 0

    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE tenant SET consume_module_enabled = false WHERE id = :tenant_id"),
            {"tenant_id": world.tenant_id},
        )
    status, off = _get(auth_client, world, "director-all", "purchasing", limit=500)
    assert status == 200
    assert "consumption_follows_receipts" in off["meta"]["notes"]
    assert all("use_status" not in row for row in off["comparisons"])


def test_monthly_purchases_zero_fill_every_month_and_agree_with_committed_spend(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="insights-monthly")
    window = {"from": "2026-04-15", "to": "2026-06-30"}
    status, body = _get(auth_client, world, "viewer", "purchasing/monthly", **window)
    assert (status, body["error"]["error_code"]) == (403, "INSIGHTS_COST_FORBIDDEN")

    status, monthly = _get(auth_client, world, "director-all", "purchasing/monthly", **window)
    assert status == 200
    assert monthly["months"] == ["2026-04-01", "2026-05-01", "2026-06-01"]
    assert monthly["products"]
    assert all(len(row["cells"]) == 3 for row in monthly["products"])
    assert all(cell["lines"] >= 0 and "quantity" in cell for row in monthly["products"] for cell in row["cells"])

    status, committed = _get(auth_client, world, "director-all", "purchasing", **window)
    assert status == 200
    expected = _money(
        [{"currency": row["currency"], "amount": row["amount"]} for row in committed["committed"]["total"]]
    )
    spent: dict[str, Decimal] = {}
    for row in monthly["products"]:
        for cell in row["cells"]:
            for money in cell["money"]:
                spent[money["currency"]] = spent.get(money["currency"], D(0)) + D(money["amount"])
    assert {code: amount for code, amount in spent.items() if amount} == {
        code: amount for code, amount in expected.items() if amount
    }

    # The month follows the order's purchase (invoice) date, not the day it was confirmed.
    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE purchase_order SET invoice_date = DATE '2026-05-20' WHERE tenant_id = :tenant_id"),
            {"tenant_id": world.tenant_id},
        )
    status, moved = _get(auth_client, world, "director-all", "purchasing/monthly", **window)
    assert status == 200
    lines_by_month = [sum(row["cells"][index]["lines"] for row in moved["products"]) for index in range(3)]
    assert lines_by_month[0] == 0
    assert lines_by_month[1] > 0
    assert lines_by_month[2] == 0


def test_scope_decides_what_each_user_reads_and_tenants_never_leak(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-scope")
    everyone = {"USD": D(1550), "COP": D(2_200_000)}

    status, body = _get(auth_client, world, "director-all", "overview")
    assert status == 200
    assert body["meta"]["cost_visible"] is True
    assert body["meta"]["scope"]["sites"] == 2
    assert _overview_money(body, "received") == everyone
    assert _overview_money(body, "consumed") == {"USD": D(440), "COP": D(2_000_000)}
    assert _overview_money(body, "waste") == {"USD": D(55)}
    previous = {row["currency"]: D(row["previous"]) for row in body["received"]["money"]}
    assert previous["USD"] == D(200)

    status, body = _get(auth_client, world, "admin", "overview")
    assert (status, _overview_money(body, "received")) == (200, everyone)
    status, body = _get(auth_client, world, "admin", "overview", site_id=str(world.site_b))
    assert (status, _overview_money(body, "received")) == (200, {"COP": D(2_000_000)})  # a filter narrows an admin

    # A director on one site reads that site, and is refused the other rather than silently clipped.
    status, body = _get(auth_client, world, "director-a", "overview")
    assert status == 200
    assert body["meta"]["scope"]["sites"] == 1
    assert _overview_money(body, "received") == {"USD": D(1550), "COP": D(200_000)}
    status, body = _get(auth_client, world, "director-a", "overview", site_id=str(world.site_b))
    assert status == 403
    assert body["error"]["error_code"] == "INSIGHTS_SCOPE_FORBIDDEN"
    assert body["error"]["details"] == {"site_id": str(world.site_b)}
    status, _ = _get(auth_client, world, "director-a", "overview", site_id=str(world.site_a))
    assert status == 200

    # Another tenant with identical data changes nothing.
    other = build_world(db_engine, slug="insights-scope-other")
    for tenant in (world, other):
        status, body = _get(auth_client, tenant, "admin", "overview")
        assert (status, _overview_money(body, "received")) == (200, everyone)

    # Stored rules narrow a director further, on every read.
    with db_engine.begin() as conn:
        params = {"t": world.tenant_id, "u": world.users["director-all"]}
        conn.execute(
            text("INSERT INTO insights_user_scope (tenant_id, user_id, mode) VALUES (:t, :u, 'restricted')"),
            params,
        )
        conn.execute(
            text(
                "INSERT INTO insights_scope_rule (tenant_id, id, user_id, dimension, value) "
                "VALUES (:t, :id, :u, 'item_class', 'feed_ingredient')"
            ),
            {**params, "id": uuid.uuid4()},
        )
    status, body = _get(auth_client, world, "director-all", "overview")
    assert status == 200
    assert body["meta"]["scope"]["mode"] == "restricted"
    assert body["meta"]["scope"]["item_classes"] == ["feed_ingredient"]
    assert _overview_money(body, "received") == {"COP": D(2_200_000)}
    status, spend = _get(auth_client, world, "director-all", "purchasing", item_class="supply")
    assert status == 200
    assert spend["received"]["groups"] == []


def test_stock_reports_cover_excess_and_stock_outs_and_a_scenario_changes_only_its_own_view(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="insights-stock")
    status, body = _get(auth_client, world, "director-all", "stock", limit=50)
    assert status == 200
    rows = {(r["place"]["item_code"], r["place"]["site_code"]): r for r in body["rows"]}

    feed_b = rows[("FEED", "SITE-B")]
    assert D(feed_b["on_hand"]) == D(100)
    assert D(feed_b["daily_demand"]) == D(30)
    assert feed_b["status"] == "at_risk"

    med_a = rows[("MED", "SITE-A")]
    assert D(med_a["on_hand"]) == D(125)
    assert med_a["status"] == "excess"
    assert D(med_a["excess_quantity"]) > 0
    assert feed_b["min_level"] == med_a["max_level"] == "system"

    assert rows[("FEED", "SITE-A")]["status"] == "stock_out"
    assert _money(body["inventory_value"]) == {"USD": D(1255), "COP": D(200_000)}
    assert {s["status"] for s in body["statuses"]} >= {"at_risk", "excess", "stock_out"}

    status, filtered = _get(auth_client, world, "admin", "stock", status="excess")
    assert status == 200
    assert {row["status"] for row in filtered["rows"]} == {"excess"}

    status, scenario = _get(auth_client, world, "admin", "stock", cover_min_days=2, limit=50)
    assert status == 200
    scenario_row = _feed_b(scenario)
    assert (scenario_row["status"], scenario_row["min_level"], D(scenario_row["min_days"])) == ("ok", "scenario", D(2))
    assert scenario_row["max_level"] == "system"
    assert "cover_scenario_not_saved" in scenario["meta"]["notes"]

    status, plain = _get(auth_client, world, "admin", "stock", limit=50)
    assert (_feed_b(plain)["status"], _feed_b(plain)["min_level"]) == ("at_risk", "system")  # nothing was saved
    assert "cover_scenario_not_saved" not in plain["meta"]["notes"]


def test_stock_and_waste_group_by_production_stage(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-stage")
    stage = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO production_stage (tenant_id, id, code, name) VALUES (:t, :i, 'GROW', 'Grower')"),
            {"t": world.tenant_id, "i": stage},
        )
        conn.execute(
            text("UPDATE site SET production_stage_id = :s WHERE tenant_id = :t AND id = :i"),
            {"s": stage, "t": world.tenant_id, "i": world.site_a},
        )
    status, body = _get(auth_client, world, "admin", "stock", group_by="stage")
    assert status == 200
    groups = {g["group"]["code"]: g for g in body["groups"]}
    assert set(groups) == {"GROW", "none"}
    assert groups["GROW"]["group"]["name"] == "Grower"
    assert groups["none"]["group"]["name"] == "No stage"
    med_a = next(r for r in body["rows"] if r["place"]["item_code"] == "MED")
    assert (med_a["place"]["stage_code"], med_a["place"]["stage_id"]) == ("GROW", str(stage))

    status, waste = _get(auth_client, world, "admin", "waste", group_by="stage")
    assert status == 200
    assert [g["group"]["code"] for g in waste["groups"]] == ["GROW"]  # the spill is at site A

    status, narrowed = _get(auth_client, world, "admin", "overview", stage_id=str(stage))
    assert status == 200
    assert _overview_money(narrowed, "received") == {"USD": D(1550), "COP": D(200_000)}


def test_a_stock_policy_sets_the_minimum_and_can_be_chosen_as_the_demand_basis(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="insights-policy")
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO stock_policy (tenant_id, item_id, bin_id, average_daily_demand, lead_time_days, "
                "safety_stock, quantity_uom) VALUES (:t, :i, :b, 10, 2, 60, 'kg')"
            ),
            {"t": world.tenant_id, "i": world.feed, "b": world.bin_b},
        )
    status, body = _get(auth_client, world, "admin", "stock", limit=50)
    assert status == 200
    feed_b = _feed_b(body)
    assert D(feed_b["daily_demand"]) == D(30)  # still the trailing demand
    assert (feed_b["min_level"], D(feed_b["min_days"])) == ("stock_policy", D(4))  # 2 days + 60 kg / 30 kg per day
    assert feed_b["status"] == "at_risk"  # 3.3 days of cover

    _, scenario = _get(auth_client, world, "admin", "stock", cover_min_days=1, limit=50)
    assert _feed_b(scenario)["min_level"] == "scenario"  # an explicit scenario beats the policy

    status, by_policy = _get(auth_client, world, "admin", "stock", cover_basis="stock_policy", limit=50)
    assert status == 200
    feed_b = _feed_b(by_policy)
    assert (feed_b["demand_basis"], feed_b["basis_level"]) == ("stock_policy", "scenario")
    assert D(feed_b["daily_demand"]) == D(10)
    assert D(feed_b["min_days"]) == D(8)  # 2 days + 60 kg / 10 kg per day
    assert feed_b["status"] == "ok"  # 10 days of cover
    med_a = next(r for r in by_policy["rows"] if r["place"]["item_code"] == "MED")
    assert med_a["demand_basis"] == "trailing_days"  # no policy, so it falls back


def test_waste_and_purchasing_report_the_hand_checked_figures(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-money")
    status, waste = _get(auth_client, world, "admin", "waste")
    assert status == 200
    assert waste["movements"] == 1
    assert _money([{"currency": r["currency"], "amount": r["amount"]} for r in waste["total"]]) == {"USD": D(55)}
    reasons = [reason for group in waste["groups"] for reason in group["reasons"]]
    assert [r["reason_code"] for r in reasons] == ["spill"]
    (rate,) = waste["rates"]
    assert rate["currency"] == "USD"
    assert round(D(rate["rate_pct"]), 2) == D("11.11")
    assert rate["above_target"] is True
    assert rate["target_level"] == "system"

    status, body = _get(auth_client, world, "director-all", "purchasing", group_by="supplier")
    assert status == 200

    def total(kpi: str) -> dict[str, Decimal]:
        return _money([{"currency": r["currency"], "amount": r["amount"]} for r in body[kpi]["total"]])

    assert total("committed") == {"USD": D(1450), "COP": D(2_200_000)}
    assert total("received") == {"USD": D(1550), "COP": D(2_200_000)}
    by_supplier = {g["group"]["code"]: _money(g["money"]) for g in body["received"]["groups"]}
    assert by_supplier["SUP2"] == {"USD": D(450)}
    sup1 = next(row for row in body["ppv"] if row["group"]["code"] == "SUP1")
    assert D(sup1["variance"]) == D(100)
    assert sup1["flagged"] is True  # 10 % over the order, tolerance is 2 %

    status, usd_only = _get(auth_client, world, "director-all", "purchasing", currency="usd")
    assert status == 200
    assert _money(usd_only["received"]["total"]) == {"USD": D(1550)}
    assert _money(usd_only["committed"]["total"]) == {"USD": D(1450)}


def test_expiry_buckets_expired_stock_and_lots_and_is_off_without_the_compliance_module(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="insights-expiry")
    status, body = _get(auth_client, world, "director-all", "expiry")
    assert status == 200
    assert [b["up_to_days"] for b in body["buckets"]] == [30, 60, 90]
    assert body["buckets"][0]["lots"] == 1  # LOT-A1, 15 days left
    assert body["expired"]["lots"] == 1  # LOT-A2
    assert body["no_expiry_lots"] == 1  # LOT-B1 (LOT-A3 is empty)
    lots = {lot["lot_code"]: lot for lot in body["lots"]}
    assert lots["LOT-A1"]["days_left"] == 15
    assert lots["LOT-A2"]["status"] == "expired"
    assert _money(body["buckets"][0]["money"]) == {"USD": D(605)}  # LOT-A1: 55 on hand × 11
    assert _money(body["expired"]["money"]) == {"USD": D(450)}
    status, soon = _get(auth_client, world, "director-all", "expiry", lot_status="expiring")
    assert status == 200
    assert {lot["lot_code"] for lot in soon["lots"]} == {"LOT-A1"}
    assert soon["expired"]["lots"] == 1

    disabled = build_world(db_engine, slug="insights-nocompliance", compliance=False)
    status, body = _get(auth_client, disabled, "admin", "expiry")
    assert status == 403
    assert body["error"]["error_code"] == "INSIGHTS_FEATURE_DISABLED"
    status, overview = _get(auth_client, disabled, "admin", "overview")
    assert status == 200
    assert "expiring" not in overview


def test_dated_feed_joins_expiry_buckets_only_when_included(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-feed-dated")
    with db_engine.begin() as conn:
        _purchase(
            conn,
            world,
            supplier=world.sup3,
            site=world.site_a,
            bin_id=world.bin_a,
            item=world.feed,
            uom="kg",
            currency="COP",
            ordered_qty=4,
            ordered_cost=5,
            confirmed=at(2026, 6, 8),
            receipt_qty=4,
            paid_cost=5,
            received=at(2026, 6, 8),
            lot_code="LOT-FEED-SOON",
            expiry=date(2026, 7, 10),
        )
    status, body = _get(auth_client, world, "director-all", "expiry")
    assert status == 200
    assert body["buckets"][0]["lots"] == 1
    assert _money(body["buckets"][0]["money"]) == {"USD": D(605)}
    assert body["no_expiry_lots"] == 1
    assert "LOT-FEED-SOON" not in {lot["lot_code"] for lot in body["lots"]}

    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO configuration_override "
                "(tenant_id, id, setting_key, scope_kind, scope_value, value) "
                "VALUES (:t, :i, 'expiry_include_feed', 'tenant', 'tenant', CAST(:v AS jsonb))"
            ),
            {"t": world.tenant_id, "i": uuid.uuid4(), "v": json.dumps(True)},
        )
    status, included = _get(auth_client, world, "director-all", "expiry")
    assert status == 200
    assert included["buckets"][0]["lots"] == 2
    assert _money(included["buckets"][0]["money"]) == {"USD": D(605), "COP": D(20)}
    assert "LOT-FEED-SOON" in {lot["lot_code"] for lot in included["lots"]}
    assert included["no_expiry_lots"] == 1


def test_bad_parameters_are_unprocessable(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-422")
    for params in (
        {"group_by": "planet"},
        {"bucket": "fortnight"},
        {"from": "2026-06-30", "to": "2026-06-01"},
        {"cover_basis": "forecast"},
        {"cover_min_days": 400},
        {"cover_max_days": 0},
    ):
        status, body = _get(auth_client, world, "admin", "stock", **params)
        assert status == 422, params
        assert body["error"]["error_code"] == "INSIGHTS_INVALID_QUERY", params
    status, body = _get(auth_client, world, "admin", "stock", **{"from": "2010-01-01", "to": "2026-06-01"})
    assert (status, body["error"]["error_code"]) == (422, "INSIGHTS_RANGE_TOO_LARGE")
    assert body["error"]["details"]["max_days"] < body["error"]["details"]["days"]
    status, body = _get(auth_client, world, "admin", "overview", group_by="supplier")
    assert status == 422  # overview offers a narrower set of groupings
    assert body["error"]["error_code"] == "INSIGHTS_INVALID_QUERY"
    status, _ = _get(auth_client, world, "admin", "stock", limit=0)
    assert status == 422  # rejected by request validation before the read runs
