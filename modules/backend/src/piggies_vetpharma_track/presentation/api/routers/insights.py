"""Management Insights HTTP routes. Read-only; every figure is derived at request time.

Money fields are absent (not zero) when the caller lacks ``insights.cost.view``, which is why
responses are serialized with ``exclude_none``. ``meta.cost_visible`` says which case applies.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.insights_ai_triage import (
    EvaluateInsightsAiTriageHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_deep_financial_analysis import (
    RunDeepFinancialAnalysisHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_reads import (
    ExpiryHandler,
    OverviewHandler,
    PurchasingHandler,
    PurchasingMonthlyHandler,
    StockHandler,
    WasteHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_support import CoverScenario, InsightsReadCommand
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.insights import InsightsFilters, InsightsInvalidQueryError
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_deep_financial_analysis_handler,
    get_idempotency_gate,
    get_insights_ai_triage_handler,
    get_insights_expiry_handler,
    get_insights_overview_handler,
    get_insights_purchasing_handler,
    get_insights_purchasing_monthly_handler,
    get_insights_stock_handler,
    get_insights_waste_handler,
    get_superset_embed_token_handler,
    get_tenant_db_session,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.insights import (
    AiTriageAspectScoreResponse,
    AiTriageDeepLinkResponse,
    AiTriageResponse,
    AspectScoreResponse,
    ExpiryInsightsResponse,
    FinancialInsightItemResponse,
    InferredAlertResponse,
    InsightsAiRequestBody,
    LocationAnalysisSliceResponse,
    MetaResponse,
    MoneyResponse,
    MonthlyPurchasingResponse,
    OverviewInsightsResponse,
    PurchasingInsightsResponse,
    StockInsightsResponse,
    SupersetEmbedTokenRequest,
    SupersetEmbedTokenResponse,
    TenantLocationFinancialAnalysisResponse,
    WasteInsightsResponse,
)

router = APIRouter(prefix="/v1/insights", tags=["insights"])

_MULTI = Query(description="Repeat the parameter to pass several values.")


def _command(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    site_id: Annotated[list[UUID] | None, _MULTI] = None,
    barn_id: Annotated[list[UUID] | None, _MULTI] = None,
    item_id: Annotated[list[UUID] | None, _MULTI] = None,
    item_class: Annotated[list[str] | None, _MULTI] = None,
    reference_product_id: Annotated[list[UUID] | None, _MULTI] = None,
    supplier_id: Annotated[list[UUID] | None, _MULTI] = None,
    stage_id: Annotated[list[UUID] | None, _MULTI] = None,
    currency: Annotated[str | None, Query(description="Keep money KPIs in this currency only.")] = None,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    group_by: Annotated[str, Query()] = "none",
    bucket: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    status: Annotated[list[str] | None, Query(description="Stock only: cover statuses to list.")] = None,
    cover_min_days: Annotated[
        int | None, Query(description="Scenario for this view only: at-risk limit in days (never saved).")
    ] = None,
    cover_max_days: Annotated[
        int | None, Query(description="Scenario for this view only: excess limit in days (never saved).")
    ] = None,
    cover_basis: Annotated[
        str | None,
        Query(description="Scenario for this view only: trailing_days, tracking_window, or stock_policy."),
    ] = None,
    as_of: Annotated[datetime | None, Query(include_in_schema=False)] = None,
) -> InsightsReadCommand:
    """Shared dimension filters, range, grouping, and bucket for every Insights read."""
    return InsightsReadCommand(
        scenario=CoverScenario(min_days=cover_min_days, max_days=cover_max_days, basis=cover_basis),
        filters=InsightsFilters(
            site_ids=frozenset(site_id or ()),
            barn_ids=frozenset(barn_id or ()),
            item_ids=frozenset(item_id or ()),
            item_classes=frozenset(item_class or ()),
            reference_product_ids=frozenset(reference_product_id or ()),
            supplier_ids=frozenset(supplier_id or ()),
            stage_ids=frozenset(stage_id or ()),
            currency=currency,
        ),
        start=from_date,
        end=to_date,
        group_by=group_by,
        bucket=bucket,
        limit=limit,
        as_of=as_of,
        statuses=tuple(status or ()),
    )


Command = Annotated[InsightsReadCommand, Depends(_command)]
Context = Annotated[AuthContext, Depends(get_auth_context)]


def _invalid(exc: ValueError) -> InsightsInvalidQueryError:
    if isinstance(exc, InsightsInvalidQueryError):
        return exc
    return InsightsInvalidQueryError(str(exc))


@router.get("/overview", response_model=OverviewInsightsResponse, response_model_exclude_none=True)
def overview(
    context: Context,
    command: Command,
    handler: Annotated[OverviewHandler, Depends(get_insights_overview_handler)],
) -> OverviewInsightsResponse:
    """Received spend, consumed cost, excess, waste, and expiring value, each against the previous range."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return OverviewInsightsResponse.model_validate(result)


@router.get("/stock", response_model=StockInsightsResponse, response_model_exclude_none=True)
def stock(
    context: Context,
    command: Command,
    handler: Annotated[StockHandler, Depends(get_insights_stock_handler)],
) -> StockInsightsResponse:
    """Inventory value, days of cover (at risk, excess, stock-out), and purchased versus consumed."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return StockInsightsResponse.model_validate(result)


@router.get("/waste", response_model=WasteInsightsResponse, response_model_exclude_none=True)
def waste(
    context: Context,
    command: Command,
    handler: Annotated[WasteHandler, Depends(get_insights_waste_handler)],
) -> WasteInsightsResponse:
    """Waste cost and rate by reason, product, site, barn, class, or supplier."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return WasteInsightsResponse.model_validate(result)


@router.get("/purchasing", response_model=PurchasingInsightsResponse, response_model_exclude_none=True)
def purchasing(
    context: Context,
    command: Command,
    handler: Annotated[PurchasingHandler, Depends(get_insights_purchasing_handler)],
) -> PurchasingInsightsResponse:
    """Committed and received spend, price variance, price trend, and the best supplier price (cost-only)."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return PurchasingInsightsResponse.model_validate(result)


@router.get("/purchasing/monthly", response_model=MonthlyPurchasingResponse, response_model_exclude_none=True)
def purchasing_monthly(
    context: Context,
    command: Command,
    handler: Annotated[PurchasingMonthlyHandler, Depends(get_insights_purchasing_monthly_handler)],
) -> MonthlyPurchasingResponse:
    """Purchases per registered product and calendar month: lines, quantity, and money (cost-only)."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return MonthlyPurchasingResponse.model_validate(result)


@router.get("/expiry", response_model=ExpiryInsightsResponse, response_model_exclude_none=True)
def expiry(
    context: Context,
    command: Command,
    handler: Annotated[ExpiryHandler, Depends(get_insights_expiry_handler)],
    lot_status: Annotated[
        Literal["expiring"] | None,
        Query(description="When expiring, the lot list skips lots that are already past their date."),
    ] = None,
) -> ExpiryInsightsResponse:
    """Value expiring per bucket and expired stock still on hand. Needs the compliance module."""
    try:
        result = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=replace(command, expiring_only=lot_status == "expiring"),
        )
    except ValueError as exc:
        raise _invalid(exc) from exc
    return ExpiryInsightsResponse.model_validate(result)


def _body_to_command(body: InsightsAiRequestBody) -> InsightsReadCommand:
    return InsightsReadCommand(
        scenario=CoverScenario(
            min_days=body.cover_min_days,
            max_days=body.cover_max_days,
            basis=body.cover_basis,
        ),
        filters=InsightsFilters(
            site_ids=frozenset(body.site_id),
            barn_ids=frozenset(body.barn_id),
            item_ids=frozenset(body.item_id),
            item_classes=frozenset(body.item_class),
            reference_product_ids=frozenset(body.reference_product_id),
            supplier_ids=frozenset(body.supplier_id),
            stage_ids=frozenset(body.stage_id),
            currency=body.currency,
        ),
        start=body.from_date,
        end=body.to_date,
        group_by="none",
        bucket=body.bucket,
        limit=body.limit,
    )


@router.post("/ai-triage", response_model=AiTriageResponse, response_model_exclude_none=True)
def ai_triage(
    body: InsightsAiRequestBody,
    context: Context,
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    handler: Annotated[EvaluateInsightsAiTriageHandler, Depends(get_insights_ai_triage_handler)],
    session: Annotated[Any, Depends(get_tenant_db_session)],
) -> AiTriageResponse | JSONResponse:
    """User-triggered on-demand Kev-0.8B triage over the filtered Insights horizon."""

    def execute() -> tuple[int, AiTriageResponse]:
        try:
            result = handler.handle(
                tenant_id=context.tenant_id,
                user_id=context.user_id,
                command=_body_to_command(body),
                force_refresh=body.force_refresh,
            )
        except ValueError as exc:
            raise _invalid(exc) from exc
        assessment = result.assessment
        response = AiTriageResponse(
            meta=MetaResponse.model_validate(result.meta),
            source=assessment.source,
            degraded=assessment.degraded,
            degraded_reason=assessment.degraded_reason,
            overall_health=assessment.overall_health,
            primary_bottleneck=assessment.primary_bottleneck,
            bottleneck_confidence=assessment.bottleneck_confidence,
            recommended_disposition=assessment.recommended_disposition,
            escalate_noul=assessment.escalate_noul,
            aspects=[
                AiTriageAspectScoreResponse(aspect=a.aspect, score=a.score, label=a.label) for a in assessment.aspects
            ],
            deep_links=[AiTriageDeepLinkResponse(href=d.href, label_key=d.label_key) for d in assessment.deep_links],
            cached=result.cached,
            latency_ms=result.latency_ms,
        )
        _persist_ai_snapshot(
            session=session,
            tenant_id=context.tenant_id,
            kind="triage",
            source=assessment.source,
            degraded=assessment.degraded,
            overall_health=assessment.overall_health,
            consensus_status=None,
            ensemble_risk_score=None,
            primary_bottleneck=assessment.primary_bottleneck,
            recommended_disposition=assessment.recommended_disposition,
            escalate_noul=assessment.escalate_noul,
            payload=response.model_dump(mode="json", exclude_none=True),
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


def _persist_ai_snapshot(  # pylint: disable=too-many-arguments
    *,
    session: Any,
    tenant_id: UUID,
    kind: str,
    source: str,
    degraded: bool,
    overall_health: str | None,
    consensus_status: str | None,
    ensemble_risk_score: Any,
    primary_bottleneck: str,
    recommended_disposition: str,
    escalate_noul: Any,
    payload: dict[str, object],
) -> None:
    """Best-effort write-through to insights_ai_assessment_snapshot for Superset v_bi_ai_assessments."""
    try:
        from piggies_vetpharma_track.infrastructure.persistence.models.insights import (
            InsightsAiAssessmentSnapshot,
        )

        snapshot = InsightsAiAssessmentSnapshot(
            tenant_id=tenant_id,
            scope_hash="latest",
            kind=kind,
            source=source,
            degraded=degraded,
            overall_health=overall_health,
            consensus_status=consensus_status,
            ensemble_risk_score=ensemble_risk_score,
            primary_bottleneck=primary_bottleneck,
            recommended_disposition=recommended_disposition,
            escalate_noul=escalate_noul,
            payload_jsonb=payload,
        )
        session.merge(snapshot)
        session.commit()
    except Exception:  # pylint: disable=broad-exception-caught
        session.rollback()


def _aspect_response(a: object) -> AspectScoreResponse:
    return AspectScoreResponse.model_validate(a)


def _slice_response(s: object) -> LocationAnalysisSliceResponse:
    return LocationAnalysisSliceResponse.model_validate(s)


@router.post("/ai-analysis", response_model=TenantLocationFinancialAnalysisResponse, response_model_exclude_none=True)
def ai_analysis(
    body: InsightsAiRequestBody,
    context: Context,
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    handler: Annotated[RunDeepFinancialAnalysisHandler, Depends(get_deep_financial_analysis_handler)],
    session: Annotated[Any, Depends(get_tenant_db_session)],
) -> TenantLocationFinancialAnalysisResponse | JSONResponse:
    """User-triggered Phase 3 FinSentQwen-14B + Kev-0.8B deep financial analysis (requires ``insights.cost.view``)."""

    def execute() -> tuple[int, TenantLocationFinancialAnalysisResponse]:
        try:
            result = handler.handle(
                tenant_id=context.tenant_id,
                user_id=context.user_id,
                command=_body_to_command(body),
                force_refresh=body.force_refresh,
            )
        except ValueError as exc:
            raise _invalid(exc) from exc
        an = result.analysis
        response = TenantLocationFinancialAnalysisResponse(
            meta=MetaResponse.model_validate(result.meta),
            source=an.source,
            degraded=an.degraded,
            degraded_reason=an.degraded_reason,
            consensus_status=an.consensus_status,
            ensemble_risk_score=an.ensemble_risk_score,
            primary_bottleneck=an.primary_bottleneck,
            recommended_disposition=an.recommended_disposition,
            escalate_noul=an.escalate_noul,
            envelope_sha256=an.envelope_sha256,
            tenant_analysis=_slice_response(an.tenant_analysis),
            site_analyses=[_slice_response(s) for s in an.site_analyses],
            insights=[
                FinancialInsightItemResponse(
                    insight_id=i.insight_id,
                    category=i.category,
                    aspect=i.aspect,
                    sentiment=i.sentiment,
                    confidence=i.confidence,
                    site_id=i.site_id,
                    site_code=i.site_code,
                    headline=i.headline,
                    narrative=i.narrative,
                    impact_money=(
                        [MoneyResponse(currency=m.currency, amount=m.amount) for m in i.impact_money]
                        if i.impact_money is not None
                        else None
                    ),
                    supporting_metrics=dict(i.supporting_metrics),
                )
                for i in an.insights
            ],
            alerts=[
                InferredAlertResponse(
                    alert_id=a.alert_id,
                    severity=a.severity,
                    category=a.category,
                    guidance_key=a.guidance_key,
                    aspect=a.aspect,
                    aspect_prob_negative=a.aspect_prob_negative,
                    confidence=a.confidence,
                    site_id=a.site_id,
                    site_code=a.site_code,
                    item_id=a.item_id,
                    item_code=a.item_code,
                    title=a.title,
                    explanation=a.explanation,
                    recommended_action=a.recommended_action,
                    exposure_money=(
                        [MoneyResponse(currency=m.currency, amount=m.amount) for m in a.exposure_money]
                        if a.exposure_money is not None
                        else None
                    ),
                    deep_links=[AiTriageDeepLinkResponse(href=d.href, label_key=d.label_key) for d in a.deep_links],
                )
                for a in an.alerts
            ],
            cached=result.cached,
            latency_ms=result.latency_ms,
        )
        _persist_ai_snapshot(
            session=session,
            tenant_id=context.tenant_id,
            kind="financial_analysis",
            source=an.source,
            degraded=an.degraded,
            overall_health=an.tenant_analysis.health_status,
            consensus_status=an.consensus_status,
            ensemble_risk_score=an.ensemble_risk_score,
            primary_bottleneck=an.primary_bottleneck,
            recommended_disposition=an.recommended_disposition,
            escalate_noul=an.escalate_noul,
            payload=response.model_dump(mode="json", exclude_none=True),
        )
        return status.HTTP_200_OK, response

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/embed-token", response_model=SupersetEmbedTokenResponse)
def superset_embed_token(
    body: SupersetEmbedTokenRequest,
    context: Context,
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
    handler: Annotated[Any, Depends(get_superset_embed_token_handler)],
) -> SupersetEmbedTokenResponse | JSONResponse:
    """Mint a short-lived Apache Superset Guest JWT scoped to the caller's tenant and site horizon."""

    def execute() -> tuple[int, SupersetEmbedTokenResponse]:
        try:
            result = handler.handle(
                tenant_id=context.tenant_id,
                user_id=context.user_id,
                dashboard_kind=body.dashboard_kind,
                filters=InsightsFilters(
                    site_ids=frozenset(body.site_id),
                    barn_ids=frozenset(body.barn_id),
                    item_ids=frozenset(body.item_id),
                    item_classes=frozenset(body.item_class),
                    reference_product_ids=frozenset(body.reference_product_id),
                    supplier_ids=frozenset(body.supplier_id),
                    stage_ids=frozenset(body.stage_id),
                    currency=body.currency,
                ),
            )
        except ValueError as exc:
            raise _invalid(exc) from exc
        return status.HTTP_200_OK, SupersetEmbedTokenResponse.model_validate(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)
