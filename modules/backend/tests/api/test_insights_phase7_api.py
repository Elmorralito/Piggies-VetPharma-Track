"""Phase 7: shared views, audited CSV, configuration import, and read-time FX."""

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
RANGE = {"from": "2026-06-01", "to": "2026-06-30", "as_of": AS_OF_PARAM}


class Api:
    """One signed-in caller."""

    def __init__(self, client: TestClient, world: World, local: str) -> None:
        self.client = client
        self.world = world
        self.token = _login(client, tenant_slug=world.slug, email=f"{local}@{world.slug}.test", password=PASSWORD)

    def headers(self, key: str | None = None) -> dict[str, str]:
        return bearer_headers(self.token, idempotency_key=key or str(uuid.uuid4()))

    def get(self, path: str, **params: object) -> tuple[int, dict[str, Any]]:
        response = self.client.get(f"/api/v1/insights/{path}", params={**RANGE, **params}, headers=self.headers())
        return response.status_code, response.json()

    def send(
        self, method: str, path: str, body: dict[str, Any] | None = None, **params: object
    ) -> tuple[int, dict[str, Any]]:
        response = self.client.request(
            method,
            f"/api/v1/insights/{path}",
            json=body,
            params=params or None,
            headers=self.headers(),
        )
        if response.status_code == 204 or not response.content:
            return response.status_code, {}
        return response.status_code, response.json()


def _grant_export(engine: Engine, world: World, role: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO role_permission (tenant_id, role_id, permission_code) VALUES (:t, :r, 'insights.export')"
            ),
            {"t": world.tenant_id, "r": world.roles[role]},
        )


def test_saved_views_are_private_until_an_administrator_shares_them(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="phase7-views")
    viewer = Api(auth_client, world, "viewer")
    status, refused = viewer.send(
        "POST",
        "saved-views",
        {"name": "North", "route": "/insights", "params": {"from": "2026-06-01"}, "shared_with_tenant": True},
    )
    assert status == 403
    assert refused["error"]["details"] == {"permission": "insights.configure"}

    status, saved = viewer.send(
        "POST",
        "saved-views",
        {"name": "North", "route": "/insights", "params": {"from": "2026-06-01", "to": "2026-06-30"}},
    )
    assert status == 200
    assert saved["mine"] is True
    assert saved["shared_with_tenant"] is False

    other = Api(auth_client, world, "director-a")
    status, hidden = other.get("saved-views")
    assert status == 200
    assert hidden["views"] == []
    status, missing = other.send(
        "PUT",
        f"saved-views/{saved['id']}",
        {"name": "Stolen", "route": "/insights", "params": {}},
        expected_version=saved["version"],
    )
    assert status == 404

    admin = Api(auth_client, world, "admin")
    status, shared = admin.send(
        "POST",
        "saved-views",
        {"name": "Shared", "route": "/insights/stock", "params": {"currency": "USD"}, "shared_with_tenant": True},
    )
    assert status == 200
    status, visible = viewer.get("saved-views")
    assert status == 200
    assert {row["name"] for row in visible["views"]} == {"North", "Shared"}


def test_csv_export_follows_cost_and_site_scope_and_is_audited(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="phase7-export")
    director = Api(auth_client, world, "director-all")
    status, refused = director.get("overview/export")
    assert status == 403
    assert refused["error"]["details"] == {"permission": "insights.export"}

    _grant_export(db_engine, world, "viewer_nocost")
    _grant_export(db_engine, world, "director")
    viewer = Api(auth_client, world, "viewer")
    status, hidden = viewer.get("overview/export")
    assert status == 200
    assert "received.money" not in hidden["csv"]
    assert hidden["rows"] > 0

    status, shown = director.get("overview/export")
    assert status == 200
    assert "received.money" in shown["csv"]
    assert "USD" in shown["csv"]

    scoped = Api(auth_client, world, "director-a")
    status, forbidden = scoped.get("overview/export", site_id=str(world.site_b))
    assert (status, forbidden["error"]["error_code"]) == (403, "INSIGHTS_SCOPE_FORBIDDEN")

    with db_engine.connect() as conn:
        audited = conn.execute(
            text("SELECT count(*) FROM outbox_event WHERE tenant_id = :t AND event_type = 'insights.exported'"),
            {"t": world.tenant_id},
        ).scalar_one()
    assert audited == 2


def test_configuration_import_rejects_another_organization_and_unknown_places(
    auth_client: TestClient, db_engine: Engine
) -> None:
    world = build_world(db_engine, slug="phase7-import")
    admin = Api(auth_client, world, "admin")
    status, exported = admin.get("settings/export")
    assert status == 200
    assert exported["tenant_id"] == str(world.tenant_id)
    assert exported["kind"] == "insights-configuration"

    status, rejected = admin.send(
        "POST",
        "settings/import",
        {
            "kind": "insights-configuration",
            "format_version": 1,
            "tenant_id": str(uuid.uuid4()),
            "overrides": [],
        },
    )
    assert status == 422

    status, missing = admin.send(
        "POST",
        "settings/import",
        {
            "kind": "insights-configuration",
            "format_version": 1,
            "overrides": [
                {
                    "key": "cover_min_days",
                    "level": "site",
                    "subject": str(uuid.uuid4()),
                    "value": 10,
                }
            ],
        },
    )
    assert status == 422
    status, after = admin.get("settings")
    assert status == 200
    cover = next(row for row in after["settings"] if row["key"] == "cover_min_days")
    assert cover["overrides"] == []

    status, repeated = admin.send(
        "POST",
        "settings/import",
        {
            "kind": "insights-configuration",
            "format_version": 1,
            "overrides": [
                {"key": "cover_max_days", "level": "item_class", "subject": "supply", "value": 40},
                {"key": "cover_max_days", "level": "item_class", "subject": "supply", "value": 50},
            ],
        },
    )
    assert status == 422
    status, untouched = admin.get("settings")
    assert next(row for row in untouched["settings"] if row["key"] == "cover_max_days")["overrides"] == []

    status, applied = admin.send(
        "POST",
        "settings/import",
        {
            "kind": "insights-configuration",
            "format_version": 1,
            "overrides": [
                {
                    "key": "cover_min_days",
                    "level": "item_class",
                    "subject": "medical_product",
                    "value": 12,
                }
            ],
        },
    )
    assert (status, applied["applied"]) == (200, 1)


def test_a_later_fx_quote_does_not_rewrite_receipt_cost(auth_client: TestClient, db_engine: Engine) -> None:
    world = build_world(db_engine, slug="phase7-fx")
    with db_engine.connect() as conn:
        before = (
            conn.execute(
                text(
                    "SELECT unit_cost FROM input_transaction WHERE tenant_id = :t "
                    "AND movement_type = 'receipt' ORDER BY id"
                ),
                {"t": world.tenant_id},
            )
            .scalars()
            .all()
        )
    assert before

    admin = Api(auth_client, world, "admin")
    status, policy = admin.send(
        "PUT",
        "fx/policy",
        {"reporting_currency": "EUR", "expected_version": 0},
    )
    assert status == 200
    assert policy["reporting_currency"] == "EUR"
    status, rate = admin.send(
        "POST",
        "fx/rates",
        {"from_currency": "USD", "to_currency": "EUR", "rate": "2", "effective_on": "2020-01-01"},
    )
    assert status == 201
    assert rate["rate"] == "2" or D(rate["rate"]) == D("2")

    director = Api(auth_client, world, "director-all")
    status, overview = director.get("overview")
    assert status == 200
    assert overview["reported"]["currency"] == "EUR"
    usd = D(next(row["amount"] for row in overview["received"]["money"] if row["currency"] == "USD"))
    assert D(overview["reported"]["received"]["amount"]) == (usd * 2).quantize(D("0.000001"))
    assert overview["turnover"]

    status, _later = admin.send(
        "POST",
        "fx/rates",
        {"from_currency": "USD", "to_currency": "EUR", "rate": "4", "effective_on": "2026-06-01"},
    )
    assert status == 201
    status, converted = director.get("overview")
    assert D(converted["reported"]["received"]["amount"]) == (usd * 4).quantize(D("0.000001"))

    with db_engine.connect() as conn:
        after = (
            conn.execute(
                text(
                    "SELECT unit_cost FROM input_transaction WHERE tenant_id = :t "
                    "AND movement_type = 'receipt' ORDER BY id"
                ),
                {"t": world.tenant_id},
            )
            .scalars()
            .all()
        )
    assert after == before
