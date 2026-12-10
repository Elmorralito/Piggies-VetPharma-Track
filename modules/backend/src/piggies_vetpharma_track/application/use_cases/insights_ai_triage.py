"""Phase 1 use case: user-triggered on-demand Insights AI triage via Kev-0.8B."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any
from uuid import UUID

from piggies_vetpharma_track.application.ports.ai_cache import AiAnalysisCachePort
from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    DecisionModelPort,
    NoulAnswer,
    ScoreAnswer,
)
from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccessResolver
from piggies_vetpharma_track.application.use_cases.insights_ai_support import (
    await_inflight_cache_json,
    build_insights_ai_cache_key,
    gather_insights_reads,
    to_port_questions,
    to_triage_snapshot_input,
)
from piggies_vetpharma_track.application.use_cases.insights_reads import (
    ExpiryHandler,
    OverviewHandler,
    PurchasingHandler,
    StockHandler,
    WasteHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_support import InsightsReadCommand, ReadMeta
from piggies_vetpharma_track.domain.insights.triage_verbalizer import (
    TriageAspectScore,
    TriageAssessment,
    TriageDeepLink,
    build_dashboard_triage_questions,
    compile_overview_triage_state,
    deterministic_fallback_triage,
    synthesize_kev_triage,
)


@dataclass(frozen=True, slots=True)
class InsightsAiTriageResult:
    """Application output for ``POST /v1/insights/ai-triage``."""

    meta: ReadMeta
    assessment: TriageAssessment
    cached: bool
    latency_ms: int


def _serialize_assessment(assessment: TriageAssessment) -> str:
    return json.dumps(
        {
            "source": assessment.source,
            "degraded": assessment.degraded,
            "degraded_reason": assessment.degraded_reason,
            "overall_health": assessment.overall_health,
            "primary_bottleneck": assessment.primary_bottleneck,
            "bottleneck_confidence": str(assessment.bottleneck_confidence),
            "recommended_disposition": assessment.recommended_disposition,
            "escalate_noul": str(assessment.escalate_noul),
            "aspects": [{"aspect": a.aspect, "score": str(a.score), "label": a.label} for a in assessment.aspects],
            "deep_links": [{"href": d.href, "label_key": d.label_key} for d in assessment.deep_links],
        }
    )


def _deserialize_assessment(raw: str) -> TriageAssessment | None:
    try:
        data = json.loads(raw)
        return TriageAssessment(
            source=str(data["source"]),
            degraded=bool(data["degraded"]),
            degraded_reason=data.get("degraded_reason"),
            overall_health=data["overall_health"],
            primary_bottleneck=str(data["primary_bottleneck"]),
            bottleneck_confidence=Decimal(str(data["bottleneck_confidence"])),
            recommended_disposition=str(data["recommended_disposition"]),
            escalate_noul=Decimal(str(data["escalate_noul"])),
            aspects=tuple(
                TriageAspectScore(
                    aspect=str(a["aspect"]),
                    score=Decimal(str(a["score"])),
                    label=str(a["label"]),
                )
                for a in data["aspects"]
            ),
            deep_links=tuple(TriageDeepLink(href=str(d["href"]), label_key=d["label_key"]) for d in data["deep_links"]),
        )
    except KeyError, TypeError, ValueError, json.JSONDecodeError:
        return None


class EvaluateInsightsAiTriageHandler:  # pylint: disable=too-many-instance-attributes
    """Run on-demand Kev-0.8B triage (or deterministic fallback) over scoped Insights reads."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        *,
        access: InsightsAccessResolver,
        overview: OverviewHandler,
        stock: StockHandler,
        purchasing: PurchasingHandler,
        waste: WasteHandler,
        expiry: ExpiryHandler,
        decision_model: DecisionModelPort,
        cache: AiAnalysisCachePort,
        cache_ttl_seconds: int = 600,
    ) -> None:
        self._access = access
        self._overview = overview
        self._stock = stock
        self._purchasing = purchasing
        self._waste = waste
        self._expiry = expiry
        self._decision_model = decision_model
        self._cache = cache
        self._cache_ttl = cache_ttl_seconds

    def _evaluate_model(
        self,
        snapshot: Any,
        *,
        cost_visible: bool,
        compliance_enabled: bool,
    ) -> TriageAssessment:
        state, _aliases = compile_overview_triage_state(snapshot)
        domain_questions = build_dashboard_triage_questions(
            cost_visible=cost_visible,
            compliance_enabled=compliance_enabled,
        )
        response = self._decision_model.evaluate(state=state, questions=to_port_questions(domain_questions))
        if response is None:
            reason = getattr(self._decision_model, "last_failure_reason", None) or "kev_unavailable"
            return deterministic_fallback_triage(snapshot, degraded_reason=reason)
        choices = {
            k: (ans.choice, ans.confidence) for k, ans in response.answers.items() if isinstance(ans, ChoiceAnswer)
        }
        scores = {k: ans.score for k, ans in response.answers.items() if isinstance(ans, ScoreAnswer)}
        nouls = {k: ans.noul for k, ans in response.answers.items() if isinstance(ans, NoulAnswer)}
        has_required = (
            "primary_bottleneck" in choices
            and "recommended_disposition" in choices
            and "escalate_to_director" in nouls
            and "overall_sentiment" in scores
        )
        if not has_required:
            return deterministic_fallback_triage(snapshot, degraded_reason="kev_incomplete_response")
        return synthesize_kev_triage(snapshot, choice_answers=choices, score_answers=scores, noul_answers=nouls)

    def handle(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: InsightsReadCommand,
        force_refresh: bool = False,
    ) -> InsightsAiTriageResult:
        """Evaluate the filtered Insights horizon on explicit user click."""
        started = time.monotonic()
        access, overview_res, stock_res, purchasing_res, waste_res, expiry_res = gather_insights_reads(
            tenant_id=tenant_id,
            user_id=user_id,
            command=command,
            access_resolver=self._access,
            overview=self._overview,
            stock=self._stock,
            purchasing=self._purchasing,
            waste=self._waste,
            expiry=self._expiry,
        )
        meta = replace(overview_res.meta, cost_visible=access.can_see_cost)
        cache_key = build_insights_ai_cache_key(
            prefix="ai_triage",
            tenant_id=tenant_id,
            access=access,
            command=command,
            meta=meta,
            overview=overview_res,
            stock=stock_res,
            purchasing=purchasing_res,
            waste=waste_res,
            expiry=expiry_res,
        )

        if not force_refresh:
            cached_raw = self._cache.get_json(cache_key)
            if cached_raw is not None:
                parsed = _deserialize_assessment(cached_raw)
                if parsed is not None and not parsed.degraded:
                    return InsightsAiTriageResult(
                        meta=meta,
                        assessment=parsed,
                        cached=True,
                        latency_ms=int((time.monotonic() - started) * 1000),
                    )

        snapshot = to_triage_snapshot_input(
            overview=overview_res,
            stock=stock_res,
            purchasing=purchasing_res,
            waste=waste_res,
            expiry=expiry_res,
            cost_visible=access.can_see_cost,
            compliance_enabled=access.compliance_enabled,
        )

        flight_acquired = self._cache.acquire_flight(cache_key, ttl_seconds=30)
        if not flight_acquired and not force_refresh:
            coalesced_raw = await_inflight_cache_json(self._cache, cache_key)
            if coalesced_raw is not None:
                parsed = _deserialize_assessment(coalesced_raw)
                if parsed is not None and not parsed.degraded:
                    return InsightsAiTriageResult(
                        meta=meta,
                        assessment=parsed,
                        cached=True,
                        latency_ms=int((time.monotonic() - started) * 1000),
                    )
        try:
            assessment = self._evaluate_model(
                snapshot,
                cost_visible=access.can_see_cost,
                compliance_enabled=access.compliance_enabled,
            )
            if not assessment.degraded:
                self._cache.set_json(cache_key, _serialize_assessment(assessment), ttl_seconds=self._cache_ttl)
        finally:
            if flight_acquired:
                self._cache.release_flight(cache_key)

        return InsightsAiTriageResult(
            meta=meta,
            assessment=assessment,
            cached=False,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
