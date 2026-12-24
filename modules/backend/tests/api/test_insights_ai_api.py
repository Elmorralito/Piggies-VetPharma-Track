"""API, RBAC, scope isolation, idempotency, cache, and outage tests for Phase 1 & Phase 3 Insights AI."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    NoulAnswer,
    ScoreAnswer,
    SystemOneQuestion,
    SystemOneResponse,
)
from piggies_vetpharma_track.application.ports.financial_aspect_model import ASPECTS, AspectScore
from piggies_vetpharma_track.infrastructure.ai.kev_systemone_client import NullDecisionClient
from piggies_vetpharma_track.infrastructure.cache.ai_analysis_cache import InMemoryTtlAiCache
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import (
    get_ai_analysis_cache,
    get_app_settings,
    get_decision_model_port,
    get_financial_aspect_model_port,
)
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers
from support.insights_world import AS_OF_PARAM, PASSWORD, World, build_world
from support.password_session import access_token


class NullFinancialAspectClient:
    """Test double replacing retired FinSentQwen NullFinancialAspectClient."""

    def score_passage(  # pylint: disable=useless-return
        self, *, company: str, passage_text: str
    ) -> dict[str, AspectScore] | None:
        del company, passage_text
        return None


RANGE = {"from": "2026-06-01", "to": "2026-06-30"}


class _RecordingKevClient:
    def __init__(self, *, degraded: bool = False) -> None:
        self.calls = 0
        self.states: list[str] = []
        self.question_keys: list[set[str]] = []
        self.degraded = degraded

    def evaluate(
        self,
        *,
        state: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        self.calls += 1
        self.states.append(state)
        self.question_keys.append(set(questions.keys()))
        if self.degraded:
            return None
        answers: dict[str, Any] = {
            "primary_bottleneck": ChoiceAnswer(choice="stock_out", confidence=Decimal("0.88")),
            "recommended_disposition": ChoiceAnswer(
                choice="approve_replenishment_or_expedite_po",
                confidence=Decimal("0.82"),
            ),
            "escalate_to_director": NoulAnswer(noul=Decimal("0.74")),
            "operations_supply_capacity": ScoreAnswer(score=Decimal("0.28")),
            "demand_commercial": ScoreAnswer(score=Decimal("0.64")),
            "outlook_expectations": ScoreAnswer(score=Decimal("0.45")),
            "overall_sentiment": ScoreAnswer(score=Decimal("0.38")),
        }
        if "financial_performance" in questions:
            answers["financial_performance"] = ScoreAnswer(score=Decimal("0.51"))
        for key in questions:
            if key.startswith("distress_site_"):
                answers[key] = NoulAnswer(noul=Decimal("0.72"))
        return SystemOneResponse(model="kev-0.8b", answers=answers)


class _RecordingFinQwenClient:
    def __init__(self, *, degraded: bool = False) -> None:
        self.calls = 0
        self.degraded = degraded

    def score_passage(
        self,
        *,
        company: str,
        passage_text: str,
    ) -> Mapping[str, AspectScore] | None:
        del company, passage_text
        self.calls += 1
        if self.degraded:
            return None
        return {
            aspect: AspectScore(
                aspect=aspect,
                label="negative",
                prob_positive=Decimal("0.1000"),
                prob_negative=Decimal("0.7200"),
                prob_no_signal=Decimal("0.1800"),
                confidence=Decimal("0.7200"),
            )
            for aspect in ASPECTS
        }


def _make_client(
    db_engine: Engine,
    *,
    kev: Any,
    finqwen: Any,
    cache: InMemoryTtlAiCache,
    settings: Settings | None = None,
) -> TestClient:
    effective_settings = settings or isolated_auth_settings()
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=effective_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: effective_settings
    app.dependency_overrides[get_decision_model_port] = lambda: kev
    app.dependency_overrides[get_financial_aspect_model_port] = lambda: finqwen
    app.dependency_overrides[get_ai_analysis_cache] = lambda: cache
    return TestClient(app)


def _login(client: TestClient, world: World, local: str) -> str:
    return str(
        access_token(
            client,
            tenant_slug=world.slug,
            email=f"{local}@{world.slug}.test",
            password=PASSWORD,
        )
    )


def _auth_only(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_ai_triage_idempotency_rbac_cost_stripping_and_cache(db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-ai-p1")
    kev = _RecordingKevClient()
    cache = InMemoryTtlAiCache()
    with _make_client(db_engine, kev=kev, finqwen=NullFinancialAspectClient(), cache=cache) as client:
        director_tok = _login(client, world, "director-all")
        viewer_tok = _login(client, world, "viewer")
        manager_tok = _login(client, world, "manager-a")

        # Missing Idempotency-Key fails closed.
        missing_key = client.post("/api/v1/insights/ai-triage", headers=_auth_only(director_tok), json=RANGE)
        assert missing_key.status_code == 422

        # Missing insights.view fails with 403.
        denied = client.post(
            "/api/v1/insights/ai-triage",
            headers=bearer_headers(manager_tok),
            json=RANGE,
        )
        assert denied.status_code == 403

        # Caller without insights.cost.view receives 200 OK cost-stripped output (NOT 403 from PurchasingHandler).
        viewer_resp = client.post(
            "/api/v1/insights/ai-triage",
            headers=bearer_headers(viewer_tok),
            json=RANGE,
        )
        assert viewer_resp.status_code == 200, viewer_resp.text
        v_body = viewer_resp.json()
        assert v_body["meta"]["cost_visible"] is False
        assert v_body["degraded"] is False
        assert v_body["source"] == "kev-0.8b"
        assert "financial_performance" not in kev.question_keys[-1]
        assert all(a["aspect"] != "financial performance" for a in v_body["aspects"])

        # Same Idempotency-Key replays cached HTTP response without invoking handler/model again.
        idem_headers = bearer_headers(director_tok)
        first = client.post("/api/v1/insights/ai-triage", headers=idem_headers, json=RANGE)
        assert first.status_code == 200
        calls_after_first = kev.calls
        replay = client.post("/api/v1/insights/ai-triage", headers=idem_headers, json=RANGE)
        assert replay.status_code == 200
        assert kev.calls == calls_after_first

        # Fresh Idempotency-Key with same filters hits AiAnalysisCachePort (cached=True, 0 new Kev calls).
        second = client.post(
            "/api/v1/insights/ai-triage",
            headers=bearer_headers(director_tok),
            json=RANGE,
        )
        assert second.status_code == 200
        assert second.json()["cached"] is True
        assert kev.calls == calls_after_first


def test_ai_triage_and_analysis_when_compliance_disabled_and_restricted_scope(db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-ai-scope", compliance=False)
    kev = _RecordingKevClient()
    fin = _RecordingFinQwenClient()
    cache = InMemoryTtlAiCache()

    # Restrict director-a strictly to site_a via scope rule.
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO insights_user_scope (tenant_id, user_id, mode)
                VALUES (:t, :u, 'restricted')
                """
            ),
            {"t": world.tenant_id, "u": world.users["director-a"]},
        )
        conn.execute(
            text(
                """
                INSERT INTO insights_scope_rule (id, tenant_id, user_id, dimension, value)
                VALUES (:id, :t, :u, 'site', :s)
                """
            ),
            {"id": uuid.uuid4(), "t": world.tenant_id, "u": world.users["director-a"], "s": str(world.site_a)},
        )

    with _make_client(db_engine, kev=kev, finqwen=fin, cache=cache) as client:
        tok_a = _login(client, world, "director-a")
        triage = client.post(
            "/api/v1/insights/ai-triage",
            headers=bearer_headers(tok_a),
            json=RANGE,
        )
        assert triage.status_code == 200, triage.text
        assert "expiring" not in kev.question_keys[-1]

        analysis = client.post(
            "/api/v1/insights/ai-analysis",
            headers=bearer_headers(tok_a),
            json=RANGE,
        )
        assert analysis.status_code == 200, analysis.text
        a_body = analysis.json()
        assert a_body["degraded"] is False
        assert a_body["source"] == "finsentqwen-14b+kev-0.8b"
        assert a_body["consensus_status"] == "confirmed_critical"
        assert str(world.site_b) not in str(a_body)
        assert all(s["site_id"] == str(world.site_a) for s in a_body["site_analyses"])

        # Viewer without insights.cost.view gets 403 on /ai-analysis.
        viewer_tok = _login(client, world, "viewer")
        forbidden = client.post(
            "/api/v1/insights/ai-analysis",
            headers=bearer_headers(viewer_tok),
            json=RANGE,
        )
        assert forbidden.status_code == 403


def test_outage_non_reliance_4_tiers_and_degraded_never_cached(db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-ai-outage")
    # Also verify non-fatal Settings when AI env vars / score head path are blank or missing.
    base_settings = isolated_auth_settings().model_copy(
        update={
            "kev_base_url": "",
        }
    )

    # Tier 4: Both AI ports are Null adapters.
    cache = InMemoryTtlAiCache()
    with _make_client(
        db_engine,
        kev=NullDecisionClient(),
        finqwen=NullFinancialAspectClient(),
        cache=cache,
        settings=base_settings,
    ) as client:
        tok = _login(client, world, "director-all")

        # Core GET /v1/insights/overview remains 100% functional.
        overview = client.get(
            "/api/v1/insights/overview",
            params={**RANGE, "as_of": AS_OF_PARAM},
            headers=_auth_only(tok),
        )
        assert overview.status_code == 200

        t1 = client.post("/api/v1/insights/ai-triage", headers=bearer_headers(tok), json=RANGE)
        assert t1.status_code == 200
        assert t1.json()["degraded"] is True
        assert t1.json()["source"] == "deterministic_fallback"
        assert t1.json()["cached"] is False

        # Degraded response must NOT be cached (second click with fresh key still computes uncached).
        a1 = client.post("/api/v1/insights/ai-analysis", headers=bearer_headers(tok), json=RANGE)
        assert a1.status_code == 200
        assert a1.json()["degraded"] is True
        assert a1.json()["source"] == "deterministic_fallback"
        assert a1.json()["cached"] is False

        a2 = client.post("/api/v1/insights/ai-analysis", headers=bearer_headers(tok), json=RANGE)
        assert a2.status_code == 200
        assert a2.json()["cached"] is False

    # Tier 2: Kev available, FinSentQwen offline.
    with _make_client(
        db_engine,
        kev=_RecordingKevClient(),
        finqwen=NullFinancialAspectClient(),
        cache=InMemoryTtlAiCache(),
    ) as client:
        tok = _login(client, world, "director-all")
        kev_only = client.post("/api/v1/insights/ai-analysis", headers=bearer_headers(tok), json=RANGE)
        assert kev_only.status_code == 200
        assert kev_only.json()["degraded"] is False
        assert kev_only.json()["source"] == "kev-0.8b+deterministic"

    # Tier 3: FinSentQwen available, Kev offline.
    with _make_client(
        db_engine,
        kev=NullDecisionClient(),
        finqwen=_RecordingFinQwenClient(),
        cache=InMemoryTtlAiCache(),
    ) as client:
        tok = _login(client, world, "director-all")
        fin_only = client.post("/api/v1/insights/ai-analysis", headers=bearer_headers(tok), json=RANGE)
        assert fin_only.status_code == 200
        assert fin_only.json()["degraded"] is True
        assert fin_only.json()["source"] == "finsentqwen-14b+deterministic"


def test_raising_financial_model_still_returns_degraded_analysis(db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-ai-raise")

    class _BoomFin:
        def score_passage(self, *, company: str, passage_text: str) -> None:
            del company, passage_text
            raise RuntimeError("score head exploded")

    with _make_client(
        db_engine,
        kev=NullDecisionClient(),
        finqwen=_BoomFin(),
        cache=InMemoryTtlAiCache(),
    ) as client:
        tok = _login(client, world, "director-all")
        analysis = client.post("/api/v1/insights/ai-analysis", headers=bearer_headers(tok), json=RANGE)
        assert analysis.status_code == 200, analysis.text
        body = analysis.json()
        assert body["degraded"] is True
        assert body["source"] == "deterministic_fallback"


def test_raising_site_financial_model_still_returns_analysis(db_engine: Engine) -> None:
    world = build_world(db_engine, slug="insights-ai-site-raise")

    class _TenantOkSiteBoom:
        def __init__(self) -> None:
            self.calls = 0

        def score_passage(self, *, company: str, passage_text: str) -> Mapping[str, AspectScore]:
            del company, passage_text
            self.calls += 1
            if self.calls > 1:
                raise RuntimeError("site score head exploded")
            return {
                aspect: AspectScore(
                    aspect=aspect,
                    label="negative",
                    prob_positive=Decimal("0.1000"),
                    prob_negative=Decimal("0.7200"),
                    prob_no_signal=Decimal("0.1800"),
                    confidence=Decimal("0.7200"),
                )
                for aspect in ASPECTS
            }

    finqwen = _TenantOkSiteBoom()
    with _make_client(
        db_engine,
        kev=_RecordingKevClient(),
        finqwen=finqwen,
        cache=InMemoryTtlAiCache(),
    ) as client:
        tok = _login(client, world, "director-all")
        analysis = client.post("/api/v1/insights/ai-analysis", headers=bearer_headers(tok), json=RANGE)
        assert analysis.status_code == 200, analysis.text
        assert finqwen.calls > 1
        body = analysis.json()
        assert body["source"] != "deterministic_fallback"
        assert body["site_analyses"] is not None
