"""Phase 3 use case: parallel Kev-0.8B + FinSentQwen-14B financial analysis with 4-tier fallback."""

from __future__ import annotations

import contextvars
import json
import logging
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any
from uuid import UUID

from piggies_vetpharma_track.application.ai_call_budget import bind_ai_deadline, reset_ai_deadline
from piggies_vetpharma_track.application.ports.ai_cache import AiAnalysisCachePort
from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    DecisionModelPort,
    NoulAnswer,
    SystemOneResponse,
)
from piggies_vetpharma_track.application.ports.financial_aspect_model import (
    AspectScore,
    FinancialAspectModelPort,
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
from piggies_vetpharma_track.domain.insights.ensemble_consensus import (
    CompiledSitePassage,
    DomainAspectScore,
    DomainDeepLink,
    FinancialInsightItem,
    InferredAlert,
    LocationAnalysisSlice,
    TenantLocationFinancialAnalysis,
    build_phase3_kev_questions,
    compile_tenant_and_site_passages,
    deterministic_site_distress_ranking,
    synthesize_ensemble_analysis,
    verify_analysis_against_facts,
)
from piggies_vetpharma_track.domain.insights.errors import (
    InsightsCostForbiddenError,
    InsightsFeatureDisabledError,
)
from piggies_vetpharma_track.domain.insights.triage_verbalizer import TriageMoneyInput

_MAX_DEEP_SITES = 3
_SITE_DISTRESS_THRESHOLD = Decimal("0.60")
# Stay under typical 60s edge/proxy timeouts so the handler can still return a
# degraded 200 instead of letting the browser see a generic gateway failure.
_WALL_BUDGET_SECONDS = 50.0
# One mega-request of triage + N site noul gates times out at KEV_TIMEOUT_SECONDS and trips
# the circuit → deep analysis always degrades. Batch distress sites so each call stays under.
_KEV_DISTRESS_BATCH_SIZE = 4
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DeepFinancialAnalysisResult:
    """Application output for ``POST /v1/insights/ai-analysis``."""

    meta: ReadMeta
    analysis: TenantLocationFinancialAnalysis
    cached: bool
    latency_ms: int
    diagnostics: Mapping[str, Any] | None = None


def _to_domain_aspects(raw: Mapping[str, AspectScore] | None) -> dict[str, DomainAspectScore] | None:
    if raw is None:
        return None
    return {
        k: DomainAspectScore(
            aspect=v.aspect,  # type: ignore[arg-type]
            label=v.label,
            prob_positive=v.prob_positive,
            prob_negative=v.prob_negative,
            prob_no_signal=v.prob_no_signal,
            confidence=v.confidence,
        )
        for k, v in raw.items()
    }


def _aspect_to_dict(a: DomainAspectScore) -> dict[str, str]:
    return {
        "aspect": a.aspect,
        "label": a.label,
        "prob_positive": str(a.prob_positive),
        "prob_negative": str(a.prob_negative),
        "prob_no_signal": str(a.prob_no_signal),
        "confidence": str(a.confidence),
    }


def _aspect_from_dict(d: Mapping[str, str]) -> DomainAspectScore:
    return DomainAspectScore(
        aspect=d["aspect"],  # type: ignore[arg-type]
        label=d["label"],  # type: ignore[arg-type]
        prob_positive=Decimal(str(d["prob_positive"])),
        prob_negative=Decimal(str(d["prob_negative"])),
        prob_no_signal=Decimal(str(d["prob_no_signal"])),
        confidence=Decimal(str(d["confidence"])),
    )


def _serialize_analysis(analysis: TenantLocationFinancialAnalysis) -> str:
    def _slice_dict(s: LocationAnalysisSlice) -> dict[str, object]:
        return {
            "site_id": str(s.site_id) if s.site_id else None,
            "site_code": s.site_code,
            "site_name": s.site_name,
            "health_status": s.health_status,
            "overall_sentiment": _aspect_to_dict(s.overall_sentiment),
            "aspects": [_aspect_to_dict(a) for a in s.aspects],
            "executive_summary": s.executive_summary,
        }

    return json.dumps(
        {
            "source": analysis.source,
            "degraded": analysis.degraded,
            "degraded_reason": analysis.degraded_reason,
            "consensus_status": analysis.consensus_status,
            "ensemble_risk_score": str(analysis.ensemble_risk_score),
            "primary_bottleneck": analysis.primary_bottleneck,
            "recommended_disposition": analysis.recommended_disposition,
            "escalate_noul": str(analysis.escalate_noul),
            "envelope_sha256": analysis.envelope_sha256,
            "tenant_analysis": _slice_dict(analysis.tenant_analysis),
            "site_analyses": [_slice_dict(s) for s in analysis.site_analyses],
            "insights": [
                {
                    "insight_id": i.insight_id,
                    "category": i.category,
                    "aspect": i.aspect,
                    "sentiment": i.sentiment,
                    "confidence": str(i.confidence),
                    "site_id": str(i.site_id) if i.site_id else None,
                    "site_code": i.site_code,
                    "headline": i.headline,
                    "narrative": i.narrative,
                    "impact_money": (
                        [{"currency": m.currency, "amount": str(m.amount)} for m in i.impact_money]
                        if i.impact_money is not None
                        else None
                    ),
                    "supporting_metrics": dict(i.supporting_metrics),
                }
                for i in analysis.insights
            ],
            "alerts": [
                {
                    "alert_id": a.alert_id,
                    "severity": a.severity,
                    "category": a.category,
                    "guidance_key": a.guidance_key,
                    "aspect": a.aspect,
                    "aspect_prob_negative": str(a.aspect_prob_negative),
                    "confidence": str(a.confidence),
                    "site_id": str(a.site_id) if a.site_id else None,
                    "site_code": a.site_code,
                    "item_id": str(a.item_id) if a.item_id else None,
                    "item_code": a.item_code,
                    "title": a.title,
                    "explanation": a.explanation,
                    "recommended_action": a.recommended_action,
                    "exposure_money": (
                        [{"currency": m.currency, "amount": str(m.amount)} for m in a.exposure_money]
                        if a.exposure_money is not None
                        else None
                    ),
                    "deep_links": [{"href": d.href, "label_key": d.label_key} for d in a.deep_links],
                }
                for a in analysis.alerts
            ],
        }
    )


def _deserialize_analysis(raw: str) -> TenantLocationFinancialAnalysis | None:
    try:
        d = json.loads(raw)

        def _slice(obj: Mapping[str, object]) -> LocationAnalysisSlice:
            return LocationAnalysisSlice(
                site_id=UUID(str(obj["site_id"])) if obj.get("site_id") else None,
                site_code=obj.get("site_code"),  # type: ignore[arg-type]
                site_name=obj.get("site_name"),  # type: ignore[arg-type]
                health_status=obj["health_status"],  # type: ignore[arg-type]
                overall_sentiment=_aspect_from_dict(obj["overall_sentiment"]),  # type: ignore[arg-type]
                aspects=tuple(_aspect_from_dict(x) for x in obj["aspects"]),  # type: ignore[attr-defined]
                executive_summary=str(obj["executive_summary"]),
            )

        return TenantLocationFinancialAnalysis(
            source=str(d["source"]),
            degraded=bool(d["degraded"]),
            degraded_reason=d.get("degraded_reason"),
            consensus_status=d["consensus_status"],
            ensemble_risk_score=Decimal(str(d["ensemble_risk_score"])),
            primary_bottleneck=str(d["primary_bottleneck"]),
            recommended_disposition=str(d["recommended_disposition"]),
            escalate_noul=Decimal(str(d["escalate_noul"])),
            envelope_sha256=str(d["envelope_sha256"]),
            tenant_analysis=_slice(d["tenant_analysis"]),
            site_analyses=tuple(_slice(s) for s in d["site_analyses"]),
            insights=tuple(
                FinancialInsightItem(
                    insight_id=str(i["insight_id"]),
                    category=i["category"],
                    aspect=i["aspect"],
                    sentiment=i["sentiment"],
                    confidence=Decimal(str(i["confidence"])),
                    site_id=UUID(str(i["site_id"])) if i.get("site_id") else None,
                    site_code=i.get("site_code"),
                    headline=str(i["headline"]),
                    narrative=str(i["narrative"]),
                    impact_money=(
                        tuple(
                            TriageMoneyInput(currency=str(m["currency"]), amount=Decimal(str(m["amount"])))
                            for m in i["impact_money"]
                        )
                        if i.get("impact_money") is not None
                        else None
                    ),
                    supporting_metrics=dict(i.get("supporting_metrics", {})),
                )
                for i in d["insights"]
            ),
            alerts=tuple(
                InferredAlert(
                    alert_id=str(a["alert_id"]),
                    severity=a["severity"],
                    category=a["category"],
                    guidance_key=str(a["guidance_key"]),
                    aspect=a["aspect"],
                    aspect_prob_negative=Decimal(str(a["aspect_prob_negative"])),
                    confidence=Decimal(str(a["confidence"])),
                    site_id=UUID(str(a["site_id"])) if a.get("site_id") else None,
                    site_code=a.get("site_code"),
                    item_id=UUID(str(a["item_id"])) if a.get("item_id") else None,
                    item_code=a.get("item_code"),
                    title=str(a["title"]),
                    explanation=str(a["explanation"]),
                    recommended_action=str(a["recommended_action"]),
                    exposure_money=(
                        tuple(
                            TriageMoneyInput(currency=str(m["currency"]), amount=Decimal(str(m["amount"])))
                            for m in a["exposure_money"]
                        )
                        if a.get("exposure_money") is not None
                        else None
                    ),
                    deep_links=tuple(
                        DomainDeepLink(href=str(dl["href"]), label_key=dl["label_key"])
                        for dl in a.get("deep_links", [])
                    ),
                )
                for a in d["alerts"]
            ),
        )
    except KeyError, TypeError, ValueError, json.JSONDecodeError:
        return None


class RunDeepFinancialAnalysisHandler:  # pylint: disable=too-many-instance-attributes
    """Co-execute FinSentQwen-14B (:8080) and Kev-0.8B (:8009) for ``insights.cost.view`` callers."""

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
        financial_model: FinancialAspectModelPort,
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
        self._financial_model = financial_model
        self._cache = cache
        self._cache_ttl = cache_ttl_seconds

    def _evaluate_kev_batched(
        self,
        *,
        state: str,
        questions: Mapping[str, Any],
        started: float,
    ) -> SystemOneResponse | None:
        """Run core triage questions, then distress-site noul gates in small batches."""
        if not questions:
            return None
        core = {key: question for key, question in questions.items() if not str(key).startswith("distress_site_")}
        distress_items = [
            (key, question) for key, question in questions.items() if str(key).startswith("distress_site_")
        ]
        merged: dict[str, Any] = {}
        model_name: str | None = None

        batches: list[Mapping[str, Any]] = []
        if core:
            batches.append(core)
        for index in range(0, len(distress_items), _KEV_DISTRESS_BATCH_SIZE):
            chunk = dict(distress_items[index : index + _KEV_DISTRESS_BATCH_SIZE])
            if chunk:
                batches.append(chunk)

        for batch in batches:
            if time.monotonic() - started >= _WALL_BUDGET_SECONDS:
                break
            try:
                response = self._decision_model.evaluate(state=state, questions=batch)
            except Exception:  # pylint: disable=broad-exception-caught
                response = None
            if response is None:
                continue
            merged.update(response.answers)
            model_name = response.model

        if not merged:
            return None
        return SystemOneResponse(model=model_name or "kev-0.8b", answers=merged)

    def _coexecute_models(
        self,
        compiled: Any,
        kev_questions: Any,
        *,
        started: float,
    ) -> tuple[Mapping[str, AspectScore] | None, SystemOneResponse | None]:
        remaining = max(1.0, _WALL_BUDGET_SECONDS - (time.monotonic() - started))
        pool = ThreadPoolExecutor(max_workers=2)
        try:
            fut_fin = pool.submit(
                contextvars.copy_context().run,
                self._financial_model.score_passage,
                company=compiled.tenant_company,
                passage_text=compiled.tenant_passage,
            )
            fut_kev = pool.submit(
                contextvars.copy_context().run,
                self._evaluate_kev_batched,
                state=compiled.combined_kev_state,
                questions=kev_questions,
                started=started,
            )
            try:
                tenant_fin_raw = fut_fin.result(timeout=remaining)
            except Exception:  # pylint: disable=broad-exception-caught
                tenant_fin_raw = None
            remaining = max(0.1, _WALL_BUDGET_SECONDS - (time.monotonic() - started))
            try:
                kev_resp = fut_kev.result(timeout=remaining)
            except Exception:  # pylint: disable=broad-exception-caught
                kev_resp = None
        finally:
            # Do not wait on a hung model HTTP call; the request must still return.
            pool.shutdown(wait=False, cancel_futures=True)
        return tenant_fin_raw, kev_resp

    def _score_distressed_sites(
        self,
        selected_sites: list[CompiledSitePassage],
        *,
        started: float,
    ) -> dict[UUID, dict[str, DomainAspectScore]]:
        site_fin: dict[UUID, dict[str, DomainAspectScore]] = {}
        for sp in selected_sites:
            if time.monotonic() - started >= _WALL_BUDGET_SECONDS:
                break
            try:
                s_raw = self._financial_model.score_passage(company=sp.company_label, passage_text=sp.passage_text)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.warning("FinSent site scoring failed; skipping remaining distressed sites")
                break
            converted = _to_domain_aspects(s_raw)
            if converted is None:
                break
            site_fin[sp.site_id] = converted
        return site_fin

    @staticmethod
    def _extract_kev_signals(
        kev_resp: Any,
        compiled: Any,
    ) -> tuple[str | None, str | None, Decimal | None, list[Any]]:
        """Extract bottleneck, disposition, escalate score, and top distressed sites from Kev."""
        if kev_resp is None:
            return None, None, None, deterministic_site_distress_ranking(compiled, max_sites=_MAX_DEEP_SITES)

        b_ans = kev_resp.answers.get("primary_bottleneck")
        d_ans = kev_resp.answers.get("recommended_disposition")
        e_ans = kev_resp.answers.get("escalate_to_director")
        scored = [
            (ans.noul, sp)
            for sp in compiled.site_passages
            if isinstance((ans := kev_resp.answers.get(f"distress_site_{sp.alias}")), NoulAnswer)
            and ans.noul >= _SITE_DISTRESS_THRESHOLD
        ]
        scored.sort(key=lambda pair: (-pair[0], pair[1].site_code))
        return (
            b_ans.choice if isinstance(b_ans, ChoiceAnswer) else None,
            d_ans.choice if isinstance(d_ans, ChoiceAnswer) else None,
            e_ans.noul if isinstance(e_ans, NoulAnswer) else None,
            [pair[1] for pair in scored[:_MAX_DEEP_SITES]],
        )

    def _run_uncached_analysis(
        self,
        snapshot: Any,
        compiled: Any,
        kev_questions: Any,
        *,
        started: float,
    ) -> TenantLocationFinancialAnalysis:
        tenant_fin_raw, kev_resp = self._coexecute_models(compiled, kev_questions, started=started)
        kev_bottleneck, kev_disposition, kev_escalate, selected_sites = self._extract_kev_signals(kev_resp, compiled)
        site_fin = self._score_distressed_sites(selected_sites, started=started) if tenant_fin_raw is not None else {}
        analysis = synthesize_ensemble_analysis(
            snapshot,
            compiled,
            tenant_finqwen=_to_domain_aspects(tenant_fin_raw),
            site_finqwen=site_fin,
            kev_bottleneck=kev_bottleneck,
            kev_disposition=kev_disposition,
            kev_escalate_noul=kev_escalate,
        )
        try:
            verify_analysis_against_facts(
                analysis,
                authorized_site_ids=compiled.authorized_site_ids,
                authorized_item_ids=compiled.authorized_item_ids,
            )
        except ValueError as exc:
            logger.warning("Phase 3 analysis guardrail rejected AI payload (%s); falling back", exc)
            analysis = synthesize_ensemble_analysis(
                snapshot,
                compiled,
                tenant_finqwen=None,
                site_finqwen={},
                kev_bottleneck=None,
                kev_disposition=None,
                kev_escalate_noul=None,
            )
            verify_analysis_against_facts(
                analysis,
                authorized_site_ids=compiled.authorized_site_ids,
                authorized_item_ids=compiled.authorized_item_ids,
            )
        return analysis

    def _collect_kev_diagnostics(self) -> dict[str, Any] | None:
        diag_fn = getattr(self._decision_model, "last_diagnostics", None)
        if not callable(diag_fn):
            return None
        raw_diag = diag_fn()
        return dict(raw_diag) if isinstance(raw_diag, Mapping) else None

    @staticmethod
    def _log_degraded_if_needed(
        analysis: TenantLocationFinancialAnalysis,
        kev_diag: Mapping[str, Any] | None,
    ) -> None:
        if analysis.degraded:
            logger.warning(
                "Deep financial analysis degraded (source=%s, reason=%s, kev_diag=%s)",
                analysis.source,
                analysis.degraded_reason,
                kev_diag,
            )

    def handle(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: InsightsReadCommand,
        force_refresh: bool = False,
    ) -> DeepFinancialAnalysisResult:
        """Execute dual-model financial analysis; degrade safely on partial or total outage."""
        started = time.monotonic()
        access = self._access.resolve(tenant_id=tenant_id, user_id=user_id)
        if not access.can_see_cost:
            raise InsightsCostForbiddenError()
        if not access.dashboard_deep_analysis_enabled:
            raise InsightsFeatureDisabledError(
                message="Deep Analysis is turned off for this organization",
                details={"flag": "dashboard_deep_analysis_enabled"},
            )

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
        meta = replace(overview_res.meta, cost_visible=True)
        cache_key = build_insights_ai_cache_key(
            prefix="ai_analysis",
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
                parsed = _deserialize_analysis(cached_raw)
                if parsed is not None and not parsed.degraded:
                    return DeepFinancialAnalysisResult(
                        meta=meta,
                        analysis=parsed,
                        cached=True,
                        latency_ms=int((time.monotonic() - started) * 1000),
                    )

        # Mask report families switched off in Insights configuration so heuristics
        # only reason over active report data feeds (never the current UI view).
        include_purchasing = access.dashboard_purchasing_enabled or access.dashboard_monthly_enabled
        snapshot = to_triage_snapshot_input(
            overview=overview_res,
            stock=stock_res,
            purchasing=purchasing_res,
            waste=waste_res,
            expiry=expiry_res,
            cost_visible=True,
            compliance_enabled=access.compliance_enabled,
            include_stock=access.dashboard_stock_enabled or access.dashboard_balance_enabled,
            include_waste=access.dashboard_waste_enabled,
            include_purchasing=include_purchasing,
            include_expiry=access.compliance_enabled,
        )
        compiled = compile_tenant_and_site_passages(snapshot)
        kev_questions = to_port_questions(
            build_phase3_kev_questions(
                compiled.kev_site_aliases,
                compliance_enabled=access.compliance_enabled,
            )
        )

        flight_acquired = self._cache.acquire_flight(cache_key, ttl_seconds=60)
        if not flight_acquired and not force_refresh:
            coalesced_raw = await_inflight_cache_json(self._cache, cache_key)
            if coalesced_raw is not None:
                parsed = _deserialize_analysis(coalesced_raw)
                if parsed is not None and not parsed.degraded:
                    return DeepFinancialAnalysisResult(
                        meta=meta,
                        analysis=parsed,
                        cached=True,
                        latency_ms=int((time.monotonic() - started) * 1000),
                    )
        deadline_token = bind_ai_deadline(started + _WALL_BUDGET_SECONDS)
        kev_diag: Mapping[str, Any] | None = None
        try:
            try:
                analysis = self._run_uncached_analysis(snapshot, compiled, kev_questions, started=started)
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("Deep analysis failed; returning deterministic fallback")
                analysis = synthesize_ensemble_analysis(
                    snapshot,
                    compiled,
                    tenant_finqwen=None,
                    site_finqwen={},
                    kev_bottleneck=None,
                    kev_disposition=None,
                    kev_escalate_noul=None,
                )
                verify_analysis_against_facts(
                    analysis,
                    authorized_site_ids=compiled.authorized_site_ids,
                    authorized_item_ids=compiled.authorized_item_ids,
                )
            kev_diag = self._collect_kev_diagnostics()
            if not analysis.degraded:
                self._cache.set_json(cache_key, _serialize_analysis(analysis), ttl_seconds=self._cache_ttl)
        finally:
            reset_ai_deadline(deadline_token)
            if flight_acquired:
                self._cache.release_flight(cache_key)

        self._log_degraded_if_needed(analysis, kev_diag)
        return DeepFinancialAnalysisResult(
            meta=meta,
            analysis=analysis,
            cached=False,
            latency_ms=int((time.monotonic() - started) * 1000),
            diagnostics={"kev": kev_diag} if kev_diag is not None else None,
        )
