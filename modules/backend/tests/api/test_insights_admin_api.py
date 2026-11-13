"""Insights administration: settings overrides and per-user scope, over HTTP.

Reads use ``support.insights_world``. The numbers that matter: MED at SITE-A holds 125 units
against a demand of 40/30 per day, so it has about 94 days of cover (excess above the default 90).
"""

# ruff: noqa: F811
# pylint: disable=redefined-outer-name
from __future__ import annotations

import uuid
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
from support.insights_world import AS_OF_PARAM, PASSWORD, World, build_world

D = Decimal
READ = {"from": "2026-06-01", "to": "2026-06-30", "as_of": AS_OF_PARAM}


class Api:
    """One signed-in caller against one world."""

    def __init__(self, client: TestClient, world: World, local: str) -> None:
        self._token = _login(client, tenant_slug=world.slug, email=f"{local}@{world.slug}.test", password=PASSWORD)
        self._client = client

    def _headers(self, key: str | None = None) -> dict[str, str]:
        return bearer_headers(self._token, idempotency_key=key)

    def get(self, path: str, **params: object) -> tuple[int, dict[str, Any]]:
        response = self._client.get(f"/api/v1/insights/{path}", params=params, headers=self._headers())
        return response.status_code, response.json()

    def put(self, path: str, body: dict[str, Any], *, key: str | None = None) -> tuple[int, dict[str, Any]]:
        response = self._client.put(f"/api/v1/insights/{path}", json=body, headers=self._headers(key))
        return response.status_code, response.json()

    def delete(self, path: str, **params: object) -> tuple[int, dict[str, Any]]:
        response = self._client.delete(f"/api/v1/insights/{path}", params=params, headers=self._headers())
        return response.status_code, response.json()


def _error(body: dict[str, Any]) -> str:
    return str(body["error"]["error_code"])


def _med_a(api: Api) -> dict[str, Any]:
    status, body = api.get("stock", **READ)
    assert status == 200
    return next(r for r in body["rows"] if r["place"]["item_code"] == "MED" and r["place"]["site_code"] == "SITE-A")


def _setting(api: Api, key: str) -> dict[str, Any]:
    status, body = api.get("settings")
    assert status == 200
    return next(entry for entry in body["settings"] if entry["key"] == key)


def _rules(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"dimension": dimension, "value": value} for dimension, value in pairs]


def _audit_events(engine: Engine, world: World, aggregate_type: str) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT aggregate_id, payload FROM outbox_event WHERE tenant_id = :t "
                "AND event_type = 'configuration.changed' AND aggregate_type = :a ORDER BY created_at, id"
            ),
            {"t": world.tenant_id, "a": aggregate_type},
        ).all()
    return [{"aggregate_id": str(r.aggregate_id), **r.payload} for r in rows]


def _overview_sites(api: Api) -> int | None:
    status, overview = api.get("overview", **READ)
    assert status == 200
    sites = overview["meta"]["scope"].get("sites")
    return None if sites is None else int(sites)


# ------------------------------------------------------------------------- access and catalog


def test_the_catalog_lists_every_setting_and_only_configurers_and_assigners_reach_it(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="adm-catalog")
    admin = Api(auth_client, world, "admin")
    status, body = admin.get("settings")
    assert status == 200
    keys = {entry["key"] for entry in body["settings"]}
    assert {"cover_min_days", "cover_max_days", "waste_rate_target_pct", "expiry_buckets_days"} <= keys

    cover = _setting(admin, "cover_max_days")
    assert cover["default"] == 90
    assert (cover["minimum"], cover["maximum"]) == ("1", "730")
    assert cover["override_levels"] == ["item", "item_class", "site"]
    assert (cover["tenant"], cover["overrides"]) == (None, [])

    mode = _setting(admin, "tracking_tolerance_mode")  # tracking bands are configurable per scope too
    assert (mode["kind"], mode["tenant_managed"], set(mode["choices"])) == ("choice", True, {"percent", "stddev"})
    alerting = _setting(admin, "tracking_metrics_alerting")
    assert (alerting["kind"], alerting["tenant_managed"]) == ("choice_set", False)
    assert alerting["default"] == ["ordered", "received", "consumed"]
    assert set(_setting(admin, "cover_demand_basis")["choices"]) == {"trailing_days", "tracking_window", "stock_policy"}

    target = world.users["director-all"]
    for local, permission in (("director-all", "insights.configure"), ("viewer", "insights.configure")):
        api = Api(auth_client, world, local)
        status, refused = api.get("settings")
        assert status == 403, local
        assert refused["error"]["details"] == {"permission": permission}
        status, _ = api.put("settings/overrides", {"key": "cover_max_days", "level": "tenant", "value": 120})
        assert status == 403, local
    for local in ("manager-a", "nobody"):
        assert Api(auth_client, world, local).get("settings")[0] == 403
    for local in ("director-all", "viewer", "manager-a"):
        api = Api(auth_client, world, local)
        status, refused = api.get(f"scope/{target}")
        assert status == 403, local
        assert refused["error"]["details"] == {"permission": "insights.scope.assign"}
        status, _ = api.put(f"scope/{target}", {"mode": "inherit_grants", "rules": [], "expected_version": 0})
        assert status == 403, local

    assert auth_client.get("/api/v1/insights/settings").status_code == 401
    assert auth_client.put("/api/v1/insights/settings/overrides", json={}).status_code == 401
    assert auth_client.get(f"/api/v1/insights/scope/{target}").status_code == 401
    token = _login(auth_client, tenant_slug=world.slug, email=f"admin@{world.slug}.test", password=PASSWORD)
    response = auth_client.put(  # a write without an idempotency key
        "/api/v1/insights/settings/overrides",
        json={"key": "cover_max_days", "level": "tenant", "value": 120},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422


# ------------------------------------------------------------------------- settings


def test_each_setting_level_narrows_the_one_above_and_drives_the_reads(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="adm-cascade")
    admin, director = Api(auth_client, world, "admin"), Api(auth_client, world, "director-all")
    before = _med_a(director)
    assert (before["status"], before["max_level"]) == ("excess", "system")
    assert D(before["daily_demand"]).quantize(D("0.01")) == D("1.33")

    status, saved = admin.put("settings/overrides", {"key": "cover_max_days", "level": "tenant", "value": 120})
    assert status == 200
    assert (saved["level"], saved["subject"], saved["value"], saved["version"]) == ("tenant", "tenant", 120, 1)
    row = _med_a(director)
    assert (row["status"], row["max_level"], D(row["max_days"])) == ("ok", "tenant", D(120))
    assert _setting(admin, "cover_max_days")["tenant"]["value"] == 120

    status, saved = admin.put(
        "settings/overrides",
        {"key": "cover_max_days", "level": "site", "subject": str(world.site_a), "value": 60},
    )
    assert (status, saved["subject"]) == (200, str(world.site_a))
    row = _med_a(director)
    assert (row["status"], row["max_level"], D(row["max_days"])) == ("excess", "site", D(60))  # beats the tenant

    admin.put(
        "settings/overrides",
        {"key": "cover_max_days", "level": "item", "subject": str(world.med), "value": 200},
    )
    row = _med_a(director)
    assert (row["status"], row["max_level"]) == ("ok", "item")  # beats the site

    admin.put("settings/overrides", {"key": "cover_trailing_days", "level": "tenant", "value": 60})
    row = _med_a(director)
    assert (row["trailing_days"], D(row["daily_demand"])) == (60, D(40) / D(60))

    status, saved = admin.put(
        "settings/overrides", {"key": "waste_rate_target_pct", "level": "tenant", "value": "12.5"}
    )
    assert (status, saved["value"]) == (200, "12.5")  # decimals round-trip exactly
    (rate,) = director.get("waste", **READ)[1]["rates"]
    assert D(rate["target_pct"]) == D("12.5")
    assert rate["above_target"] is False  # 11.11 % is now under the 12.5 % target

    status, saved = admin.put(
        "settings/overrides", {"key": "expiry_buckets_days", "level": "tenant", "value": [7, 20, 45]}
    )
    assert (status, saved["value"]) == (200, [7, 20, 45])
    buckets = director.get("expiry", **READ)[1]["buckets"]
    assert [b["up_to_days"] for b in buckets] == [7, 20, 45]
    assert next(b for b in buckets if b["up_to_days"] == 20)["lots"] == 1  # LOT-A1, 15 days left

    status, _ = admin.put("settings/overrides", {"key": "insights_cost_enabled", "level": "tenant", "value": False})
    assert status == 200
    status, overview = director.get("overview", **READ)
    assert (status, overview["meta"]["cost_visible"]) == (200, False)
    assert "money" not in overview["received"]
    status, refused = director.get("purchasing", **READ)
    assert (status, _error(refused)) == (403, "INSIGHTS_COST_FORBIDDEN")


def test_changes_are_versioned_revocable_and_a_retried_write_replays(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="adm-version")
    admin, director = Api(auth_client, world, "admin"), Api(auth_client, world, "director-all")
    body = {"key": "cover_min_days", "level": "tenant", "value": 10}
    status, first = admin.put("settings/overrides", body)
    assert (status, first["version"]) == (200, 1)

    status, again = admin.put("settings/overrides", body)  # creating what already exists
    assert (status, _error(again)) == (409, "STALE_VERSION")
    status, second = admin.put("settings/overrides", {**body, "value": 11, "expected_version": 1})
    assert (status, second["version"], second["value"], second["id"]) == (200, 2, 11, first["id"])
    status, stale = admin.put("settings/overrides", {**body, "value": 12, "expected_version": 1})
    assert (status, _error(stale), stale["error"]["details"]) == (409, "STALE_VERSION", {"current_version": 2})
    assert _setting(admin, "cover_min_days")["tenant"]["value"] == 11
    status, gone = admin.put("settings/overrides", {**body, "key": "cover_max_days", "expected_version": 3})
    assert (status, _error(gone)) == (409, "STALE_VERSION")  # nothing to replace

    retried = {"key": "cover_max_days", "level": "tenant", "value": 120}
    sent = admin.put("settings/overrides", retried, key="retry-1")
    assert sent[0] == 200
    assert admin.put("settings/overrides", retried, key="retry-1") == sent  # the client never saw the first answer
    fresh = admin.put("settings/overrides", retried, key="retry-2")  # a new intent to create what now exists
    assert (fresh[0], _error(fresh[1])) == (409, "STALE_VERSION")

    saved = sent[1]  # revoking returns to the next level up
    assert _med_a(director)["status"] == "ok"
    status, wrong = admin.delete(f"settings/overrides/{saved['id']}", expected_version=7)
    assert (status, _error(wrong)) == (409, "STALE_VERSION")
    assert _med_a(director)["status"] == "ok"
    status, removed = admin.delete(f"settings/overrides/{saved['id']}", expected_version=1)
    assert (status, removed["id"]) == (200, saved["id"])
    row = _med_a(director)
    assert (row["status"], row["max_level"]) == ("excess", "system")
    assert _setting(admin, "cover_max_days")["tenant"] is None
    status, missing = admin.delete(f"settings/overrides/{saved['id']}", expected_version=1)
    assert (status, _error(missing)) == (404, "INSIGHTS_CONFIG_NOT_FOUND")
    status, recreated = admin.put("settings/overrides", retried | {"value": 100})
    assert (status, recreated["version"]) == (200, 1)  # a revoked value does not block a new one


def test_invalid_settings_are_refused_with_a_reason_and_never_cross_tenants(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="adm-invalid")
    other = build_world(db_engine, slug="adm-invalid-other")
    admin = Api(auth_client, world, "admin")
    site, ghost = str(world.site_a), str(uuid.uuid4())
    cases = [
        ({"key": "no_such_setting", "level": "tenant", "value": 1}, "unknown setting"),
        ({"key": "cover_max_days", "level": "tenant", "value": -1}, "at least"),
        ({"key": "cover_max_days", "level": "tenant", "value": 5000}, "at most"),
        ({"key": "cover_max_days", "level": "tenant", "value": 1.5}, "whole number"),
        ({"key": "insights_cost_enabled", "level": "tenant", "value": "yes"}, "true or false"),
        ({"key": "expiry_buckets_days", "level": "tenant", "value": [60, 30]}, "ascending"),
        ({"key": "expiry_buckets_days", "level": "site", "subject": site, "value": [30]}, "cannot be"),
        ({"key": "insights_cost_enabled", "level": "item", "subject": str(world.med), "value": False}, "cannot be"),
        ({"key": "cover_max_days", "level": "planet", "subject": "x", "value": 10}, "cannot be overridden"),
        ({"key": "cover_max_days", "level": "site", "subject": "not-an-id", "value": 10}, "must be an id"),
        ({"key": "cover_max_days", "level": "site", "subject": ghost, "value": 10}, "No such site"),
        ({"key": "cover_max_days", "level": "item", "subject": ghost, "value": 10}, "No such item"),
        ({"key": "cover_max_days", "level": "item_class", "subject": "gadget", "value": 10}, "unknown item class"),
        ({"key": "cover_max_days", "level": "tenant", "subject": "somewhere", "value": 10}, "no subject"),
        ({"key": "cover_max_days", "level": "site", "subject": str(other.site_a), "value": 10}, "No such site"),
        ({"key": "tracking_tolerance_value", "level": "tenant", "value": 10}, "tenant settings"),
        ({"key": "tracking_tolerance_mode", "level": "site", "subject": site, "value": "sigma"}, "must be one of"),
    ]
    for body, expected in cases:
        status, found = admin.put("settings/overrides", body)
        assert status == 422, body
        assert _error(found) == "INSIGHTS_CONFIG_INVALID", body
        assert expected in found["error"]["message"], (body, found["error"]["message"])
    status, _ = admin.put("settings/overrides", {"key": "cover_max_days", "level": "tenant"})
    assert status == 422  # no value at all
    assert all(e["tenant"] is None and e["overrides"] == [] for e in admin.get("settings")[1]["settings"])

    status, saved = admin.put(  # tenant-managed settings still take narrower overrides
        "settings/overrides",
        {"key": "tracking_tolerance_value", "level": "item_class", "subject": "supply", "value": "40"},
    )
    assert (status, saved["value"]) == (200, "40")

    # A value saved by one tenant is invisible to another.
    Api(auth_client, world, "admin").put(
        "settings/overrides", {"key": "cover_max_days", "level": "tenant", "value": 120}
    )
    second = Api(auth_client, other, "admin")
    assert _setting(second, "cover_max_days")["tenant"] is None
    assert _med_a(Api(auth_client, other, "director-all"))["status"] == "excess"


# ----------------------------------------------------------------------------- scope


def test_a_scope_assignment_changes_what_the_user_reads_and_is_versioned(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="adm-scope")
    admin, director = Api(auth_client, world, "admin"), Api(auth_client, world, "director-all")
    target = world.users["director-all"]
    site_a, site_b = str(world.site_a), str(world.site_b)

    status, stored = admin.get(f"scope/{target}")
    assert status == 200
    assert (stored["mode"], stored["version"], stored["rules"]) == ("inherit_grants", 0, [])
    assert _overview_sites(director) == 2

    status, saved = admin.put(
        f"scope/{target}",
        {
            "mode": "restricted",
            "rules": _rules(("site", site_b), ("item_class", "feed_ingredient")),
            "expected_version": 0,
        },
    )
    assert (status, saved["mode"], saved["version"]) == (200, "restricted", 1)
    assert {(r["dimension"], r["value"]) for r in saved["rules"]} == {
        ("site", site_b),
        ("item_class", "feed_ingredient"),
    }
    _, narrow = director.get("overview", **READ)
    assert (narrow["meta"]["scope"]["mode"], narrow["meta"]["scope"]["sites"]) == ("restricted", 1)
    assert {r["currency"]: D(r["amount"]) for r in narrow["received"]["money"]} == {"COP": D(2_000_000)}
    status, refused = director.get("overview", site_id=site_a, **READ)
    assert (status, _error(refused)) == (403, "INSIGHTS_SCOPE_FORBIDDEN")

    restrict = {"mode": "restricted", "rules": _rules(("site", site_a))}
    status, body = admin.put(f"scope/{target}", {**restrict, "expected_version": 0})
    assert (status, _error(body), body["error"]["details"]) == (409, "STALE_VERSION", {"current_version": 1})
    assert admin.put(f"scope/{target}", {**restrict, "expected_version": 5})[0] == 409
    stranger = world.users["director-a"]  # nothing stored, so it cannot be updated as if it had something
    assert admin.put(f"scope/{stranger}", {**restrict, "expected_version": 1})[0] == 409

    status, second = admin.put(f"scope/{target}", {**restrict, "expected_version": 1})  # drops the old rules
    assert (status, second["version"]) == (200, 2)
    assert [(r["dimension"], r["value"]) for r in second["rules"]] == [("site", site_a)]
    assert director.get("overview", site_id=site_a, **READ)[0] == 200

    # A rule revoked earlier can be put back: the active-rule index only covers live rows.
    status, third = admin.put(
        f"scope/{target}", {"mode": "restricted", "rules": _rules(("site", site_b)), "expected_version": 2}
    )
    assert (status, third["version"]) == (200, 3)
    assert {r["currency"] for r in director.get("overview", **READ)[1]["received"]["money"]} == {"COP"}

    status, reset = admin.put(f"scope/{target}", {"mode": "inherit_grants", "rules": [], "expected_version": 3})
    assert (status, reset["mode"], reset["rules"]) == (200, "inherit_grants", [])
    assert _overview_sites(director) == 2


def test_only_a_tenant_admin_may_grant_the_whole_tenant(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="adm-scope-tenant")
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO role_permission (tenant_id, role_id, permission_code) "
                "VALUES (:t, :r, 'insights.scope.assign')"
            ),
            {"t": world.tenant_id, "r": world.roles["viewer_nocost"]},
        )
    admin, assigner = Api(auth_client, world, "admin"), Api(auth_client, world, "viewer")
    reader, target = Api(auth_client, world, "director-a"), world.users["director-a"]
    assert _overview_sites(reader) == 1

    status, body = assigner.put(f"scope/{target}", {"mode": "tenant", "rules": [], "expected_version": 0})
    assert (status, body["error"]["details"]) == (403, {"mode": "tenant"})
    assert admin.get(f"scope/{target}")[1]["version"] == 0
    status, saved = assigner.put(
        f"scope/{target}",
        {"mode": "restricted", "rules": _rules(("site", str(world.site_a))), "expected_version": 0},
    )
    assert (status, saved["mode"]) == (200, "restricted")

    status, _ = admin.put(f"scope/{target}", {"mode": "tenant", "rules": [], "expected_version": 1})
    assert status == 200
    assert _overview_sites(reader) is None  # a site-scoped user now reads the whole tenant


def test_invalid_scopes_are_refused_and_every_dimension_can_be_a_rule(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="adm-scope-invalid")
    other = build_world(db_engine, slug="adm-scope-other")
    admin = Api(auth_client, world, "admin")
    target = world.users["director-all"]
    site, ghost = str(world.site_a), str(uuid.uuid4())
    cases = [
        ({"mode": "everything", "rules": []}, "mode must be"),
        ({"mode": "restricted", "rules": []}, "at least one rule"),
        ({"mode": "inherit_grants", "rules": _rules(("site", site))}, "only apply in restricted"),
        ({"mode": "restricted", "rules": _rules(("galaxy", "x"))}, "unknown rule dimension"),
        ({"mode": "restricted", "rules": _rules(("item_class", "gadget"))}, "unknown item class"),
        ({"mode": "restricted", "rules": _rules(("site", "not-an-id"))}, "must be an id"),
        ({"mode": "restricted", "rules": _rules(("site", ghost))}, "do not exist"),
        ({"mode": "restricted", "rules": _rules(("supplier", ghost), ("barn", ghost))}, "do not exist"),
    ]
    for body, expected in cases:
        status, found = admin.put(f"scope/{target}", {**body, "expected_version": 0})
        assert status == 422, body
        assert _error(found) == "INSIGHTS_CONFIG_INVALID", body
        assert expected in found["error"]["message"], (body, found["error"]["message"])
    _, found = admin.put(
        f"scope/{target}", {"mode": "restricted", "rules": _rules(("site", ghost)), "expected_version": 0}
    )
    assert found["error"]["details"] == {"missing": [{"dimension": "site", "value": ghost}]}
    assert admin.get(f"scope/{target}")[1]["version"] == 0  # nothing was stored

    for stranger in (uuid.uuid4(), other.users["director-all"]):  # unknown, or another tenant's user
        status, body = admin.get(f"scope/{stranger}")
        assert (status, _error(body)) == (404, "INSIGHTS_CONFIG_NOT_FOUND")
        status, body = admin.put(f"scope/{stranger}", {"mode": "inherit_grants", "rules": [], "expected_version": 0})
        assert (status, _error(body)) == (404, "INSIGHTS_CONFIG_NOT_FOUND")

    status, saved = admin.put(
        f"scope/{target}",
        {
            "mode": "restricted",
            "rules": _rules(
                ("site", site),
                ("barn", str(world.barn_a)),
                ("item", str(world.med)),
                ("supplier", str(world.sup1)),
                ("item_class", "supply"),
            ),
            "expected_version": 0,
        },
    )
    assert status == 200
    assert {r["dimension"] for r in saved["rules"]} == {"site", "barn", "item", "supplier", "item_class"}


def test_every_accepted_change_is_audited_with_before_and_after_and_a_refused_one_is_not(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="adm-audit")
    admin, actor = Api(auth_client, world, "admin"), str(world.users["admin"])
    assert admin.put("settings/overrides", {"key": "cover_max_days", "level": "tenant", "value": -1})[0] == 422
    director = Api(auth_client, world, "director-all")
    assert director.put("settings/overrides", {"key": "cover_max_days", "level": "tenant", "value": 10})[0] == 403
    assert _audit_events(db_engine, world, "configuration_override") == []

    body = {"key": "cover_max_days", "level": "site", "subject": str(world.site_a), "value": 60}
    _, saved = admin.put("settings/overrides", body)
    admin.put("settings/overrides", {**body, "value": 75, "expected_version": 1})
    admin.delete(f"settings/overrides/{saved['id']}", expected_version=2)
    events = _audit_events(db_engine, world, "configuration_override")
    assert [(e["action"], e["before"], e["after"], e["version"]) for e in events] == [
        ("created", None, 60, 1),
        ("updated", 60, 75, 2),
        ("revoked", 75, None, 2),
    ]
    for event in events:
        assert event["aggregate_id"] == saved["id"]
        assert event["actor_user_id"] == actor
        assert (event["setting_key"], event["level"], event["subject"]) == ("cover_max_days", "site", str(world.site_a))

    target = world.users["director-all"]
    admin.put(
        f"scope/{target}", {"mode": "restricted", "rules": _rules(("site", str(world.site_a))), "expected_version": 0}
    )
    admin.put(f"scope/{target}", {"mode": "inherit_grants", "rules": [], "expected_version": 1})
    first, second = _audit_events(db_engine, world, "insights_user_scope")
    assert first["aggregate_id"] == second["aggregate_id"] == str(target)
    assert first["actor_user_id"] == actor
    assert first["before"] == {"mode": "inherit_grants", "version": 0, "rules": []}
    assert first["after"] == {
        "mode": "restricted",
        "version": 1,
        "rules": [{"dimension": "site", "value": str(world.site_a)}],
    }
    assert (second["before"]["mode"], second["after"]) == (
        "restricted",
        {"mode": "inherit_grants", "version": 2, "rules": []},
    )


def test_expiry_settings_are_refused_when_compliance_is_off(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="adm-expiry-off", compliance=False)
    admin = Api(auth_client, world, "admin")
    status, body = admin.put("settings/overrides", {"key": "expiry_scan_within_days", "level": "tenant", "value": 45})
    assert status == 403
    assert body["error"]["error_code"] == "INSIGHTS_FEATURE_DISABLED"


def test_expiry_revoke_is_refused_when_compliance_is_off(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="adm-expiry-revoke", compliance=True)
    admin = Api(auth_client, world, "admin")
    status, saved = admin.put("settings/overrides", {"key": "expiry_include_feed", "level": "tenant", "value": True})
    assert status == 200
    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE tenant SET compliance_module_enabled = false WHERE id = :id"),
            {"id": world.tenant_id},
        )
    status, body = admin.delete(f"settings/overrides/{saved['id']}", expected_version=saved["version"])
    assert status == 403
    assert body["error"]["error_code"] == "INSIGHTS_FEATURE_DISABLED"
