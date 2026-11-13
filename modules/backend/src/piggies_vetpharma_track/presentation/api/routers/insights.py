"""Management Insights HTTP routes. Read-only; every figure is derived at request time.

Money fields are absent (not zero) when the caller lacks ``insights.cost.view``, which is why
responses are serialized with ``exclude_none``. ``meta.cost_visible`` says which case applies.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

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
    get_insights_expiry_handler,
    get_insights_overview_handler,
    get_insights_purchasing_handler,
    get_insights_purchasing_monthly_handler,
    get_insights_stock_handler,
    get_insights_waste_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.insights import (
    ExpiryInsightsResponse,
    MonthlyPurchasingResponse,
    OverviewInsightsResponse,
    PurchasingInsightsResponse,
    StockInsightsResponse,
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
