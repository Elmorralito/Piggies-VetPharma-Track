# ruff: noqa: F811
"""Phase 6 story tenant: overview totals, scope, price variance, and balance alerts.

Figures are the ones documented in ``support.insights_stories``. Balance alerts are read
through the tracker handler at the fixture instant, because the HTTP tracker always uses now.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from api.test_tenant_settings_api import (  # noqa: F401  # pylint: disable=unused-import
    _login,
    auth_client,
    auth_settings,
)
from piggies_vetpharma_track.application.use_cases.list_consumption_tracking import (
    ListConsumptionTrackingCommand,
    ListConsumptionTrackingHandler,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.consumption_tracking import (
    SqlAlchemyConsumptionTrackingQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import SqlAlchemyInsightsQuery
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from piggies_vetpharma_track.presentation.api.deps import _insights_access
from support.http_headers import bearer_headers
from support.insights_stories import (
    AS_OF,
    CONSUMED,
    CONSUMED_PREVIOUS,
    EXCESS_VALUE,
    EXPIRING_FIRST_BUCKET,
    LEAD_TIME_DAYS,
    POLICY_LEAD_TIME_DAYS,
    PPV_ORDERED,
    PPV_PCT,
    PPV_VARIANCE,
    RANGE,
    RECEIVED,
    RESTRICTED_RECEIVED,
    WASTE,
    Stories,
    build_stories,
)
from support.insights_world import PASSWORD

D = Decimal


def _get(client: TestClient, stories: Stories, local: str, path: str, **params: object) -> tuple[int, dict[str, Any]]:
    token = _login(client, tenant_slug=stories.slug, email=f"{local}@{stories.slug}.test", password=PASSWORD)
    response = client.get(f"/api/v1/insights/{path}", params={**RANGE, **params}, headers=bearer_headers(token))
    return response.status_code, response.json()


def _money(rows: list[dict[str, Any]] | None) -> dict[str, Decimal]:
    return {row["currency"]: D(row["amount"]) for row in rows or []}


@contextmanager
def _tracker(db_engine: Engine, stories: Stories) -> Iterator[ListConsumptionTrackingHandler]:
    session: Session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    set_tenant_rls_context(session, stories.tenant_id)
    try:
        yield ListConsumptionTrackingHandler(
            query=SqlAlchemyConsumptionTrackingQuery(session),
            access=_insights_access(session),
            facts=SqlAlchemyInsightsQuery(session),
        )
    finally:
        session.close()


def test_stories_reproduce_overview_totals_scope_and_balance_alerts(auth_client: TestClient, db_engine: Engine) -> None:
    stories = build_stories(db_engine, slug="insights-stories")

    with db_engine.begin() as conn:
        zones = dict(
            conn.execute(
                text("SELECT code, timezone FROM site WHERE tenant_id = :t"),
                {"t": stories.tenant_id},
            ).all()
        )
        barns = dict(
            conn.execute(
                text(
                    "SELECT s.code, count(b.id) FROM barn b "
                    "JOIN site s ON s.tenant_id = b.tenant_id AND s.id = b.site_id "
                    "WHERE b.tenant_id = :t GROUP BY s.code"
                ),
                {"t": stories.tenant_id},
            ).all()
        )
        stages = dict(
            conn.execute(
                text(
                    "SELECT s.code, ps.code FROM site s "
                    "JOIN production_stage ps ON ps.tenant_id = s.tenant_id AND ps.id = s.production_stage_id "
                    "WHERE s.tenant_id = :t"
                ),
                {"t": stories.tenant_id},
            ).all()
        )
        elapsed, policy = conn.execute(
            text(
                "SELECT (r.received_at - po.confirmed_at), sp.lead_time_days "
                "FROM purchase_order po "
                "JOIN purchase_order_line pol ON pol.tenant_id = po.tenant_id AND pol.purchase_order_id = po.id "
                "JOIN purchase_order_line_receipt r ON r.tenant_id = pol.tenant_id "
                "AND r.purchase_order_line_id = pol.id "
                "JOIN inventory_item i ON i.tenant_id = pol.tenant_id AND i.id = pol.item_id "
                "JOIN stock_policy sp ON sp.tenant_id = i.tenant_id AND sp.item_id = i.id "
                "WHERE po.tenant_id = :t AND i.code = 'PPV'"
            ),
            {"t": stories.tenant_id},
        ).one()
    assert zones == {"NORTH": "America/Bogota", "SOUTH": "America/Mexico_City"}
    assert barns == {"NORTH": 2, "SOUTH": 2}
    assert stages == {"NORTH": "NURSERY", "SOUTH": "FINISH"}
    assert elapsed.total_seconds() == float(LEAD_TIME_DAYS * 86400)
    assert D(policy) == POLICY_LEAD_TIME_DAYS

    status, body = _get(auth_client, stories, "director-tenant", "overview")
    assert status == 200
    assert body["meta"]["scope"]["mode"] == "tenant"
    assert _money(body["received"]["money"]) == RECEIVED
    assert _money(body["consumed"]["money"]) == CONSUMED
    assert {row["currency"]: D(row["previous"]) for row in body["consumed"]["money"]} == CONSUMED_PREVIOUS
    assert _money(body["waste"]["money"]) == WASTE
    assert body["waste"]["movements"] == 2
    assert (body["excess"]["places"], body["excess"]["at_risk_places"], body["excess"]["stock_out_places"]) == (1, 1, 1)
    assert _money(body["excess"]["value"]) == EXCESS_VALUE
    assert body["expiring"]["lots"] == 1
    assert body["expiring"]["first_boundary_days"] == 30
    assert _money(body["expiring"]["money"]) == EXPIRING_FIRST_BUCKET
    assert body["expiring"]["expired_lots"] == 0

    status, expiry = _get(auth_client, stories, "director-tenant", "expiry")
    assert status == 200
    assert {bucket["up_to_days"]: bucket["lots"] for bucket in expiry["buckets"]} == {30: 1, 60: 1, 90: 1}
    assert {lot["lot_code"]: lot["days_left"] for lot in expiry["lots"]} == {
        "LOT-MED-20": 20,
        "LOT-MED-45": 45,
        "LOT-MED-80": 80,
    }

    status, waste = _get(auth_client, stories, "director-tenant", "waste")
    assert status == 200
    reasons = [reason for group in waste["groups"] for reason in group["reasons"]]
    assert {reason["reason_code"]: reason["movements"] for reason in reasons} == {
        "cold_chain_break": 1,
        "damaged": 1,
    }

    status, purchasing = _get(auth_client, stories, "director-tenant", "purchasing", group_by="supplier")
    assert status == 200
    slow = next(row for row in purchasing["ppv"] if row["group"]["code"] == "SLOW")
    assert D(slow["variance"]) == PPV_VARIANCE
    assert D(slow["ordered_amount"]) == PPV_ORDERED
    assert D(slow["variance_pct"]) == PPV_PCT
    assert slow["flagged"] is True

    status, narrow = _get(auth_client, stories, "restricted", "overview")
    assert status == 200
    assert narrow["meta"]["scope"]["mode"] == "restricted"
    assert narrow["meta"]["scope"]["barns"] == 1
    assert narrow["meta"]["scope"]["item_classes"] == ["medical_product"]
    assert _money(narrow["received"]["money"]) == RESTRICTED_RECEIVED

    with _tracker(db_engine, stories) as handler:
        command = ListConsumptionTrackingCommand(as_of=AS_OF, limit=500)
        rows = {
            row.scope.item_code: row
            for row in handler.handle(
                tenant_id=stories.tenant_id, user_id=stories.users["director-tenant"], command=command
            ).items
        }
        assert rows["HOT"].consumed.evaluation.status == "above"
        assert rows["BAND"].consumed.evaluation.status == "above"
        assert rows["BAND"].band.window.tolerance_value == D(10)
        assert dict(rows["BAND"].band.levels)["tracking_tolerance_value"] == "item"
        assert rows["FRESH"].consumed.evaluation.status == "insufficient_history"
        assert rows["COLD"].consumed.evaluation.status == "within"
        previous = {
            row.scope.item_code: row
            for row in handler.handle(
                tenant_id=stories.tenant_id,
                user_id=stories.users["director-tenant"],
                command=ListConsumptionTrackingCommand(as_of=AS_OF, period_offset=1, limit=500),
            ).items
        }
        assert previous["COLD"].consumed.evaluation.status == "below"

        summary = handler.summarize(
            tenant_id=stories.tenant_id,
            user_id=stories.users["director-tenant"],
            command=command,
        )
        assert (summary.above, summary.below, summary.insufficient_history) == (2, 1, 5)
        assert tuple((count.metric, count.above, count.below) for count in summary.by_metric) == (
            ("ordered", 0, 0),
            ("received", 0, 0),
            ("consumed", 2, 1),
        )
