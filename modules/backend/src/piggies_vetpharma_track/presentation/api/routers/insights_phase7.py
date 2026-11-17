"""Phase 7 HTTP: saved views, CSV export, FX, and configuration templates."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.use_cases.insights_phase7 import (
    DeleteSavedViewHandler,
    ExportConfigurationHandler,
    FxPolicyHandler,
    ImportConfigurationHandler,
    ListSavedViewsHandler,
    SaveSavedViewHandler,
    SaveViewCommand,
    TemplateOverride,
    UpdateSavedViewHandler,
    UpdateViewCommand,
)
from piggies_vetpharma_track.application.use_cases.insights_reads import (
    ExpiryHandler,
    OverviewHandler,
    PurchasingHandler,
    PurchasingMonthlyHandler,
    StockHandler,
    WasteHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import INSIGHTS_EXPORT
from piggies_vetpharma_track.domain.insights import InsightsInvalidQueryError, holds_permission
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_idempotency_gate,
    get_insights_expiry_handler,
    get_insights_export_configuration_handler,
    get_insights_fx_handler,
    get_insights_import_configuration_handler,
    get_insights_overview_handler,
    get_insights_purchasing_handler,
    get_insights_purchasing_monthly_handler,
    get_insights_saved_view_delete_handler,
    get_insights_saved_view_list_handler,
    get_insights_saved_view_save_handler,
    get_insights_saved_view_update_handler,
    get_insights_stock_handler,
    get_insights_waste_handler,
    get_tenant_db_session,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.insights_csv import row_count, to_csv
from piggies_vetpharma_track.presentation.api.routers.insights import _command
from piggies_vetpharma_track.presentation.api.schemas.insights import (
    ExpiryInsightsResponse,
    MonthlyPurchasingResponse,
    OverviewInsightsResponse,
    PurchasingInsightsResponse,
    StockInsightsResponse,
    WasteInsightsResponse,
)

router = APIRouter(prefix="/v1/insights", tags=["insights-phase7"])

Context = Annotated[AuthContext, Depends(get_auth_context)]
Command = Annotated[Any, Depends(_command)]


class SavedViewBody(BaseModel):
    """Filters for one Insights page. ``params`` holds the URL filters, not a free-form address."""

    name: str
    route: str
    params: dict[str, str] = Field(default_factory=dict)
    shared_with_tenant: bool = False
    is_default: bool = False


class SavedViewResponse(BaseModel):
    """One saved view. ``mine`` is false for a view someone else shared."""

    id: UUID
    name: str
    route: str
    params: dict[str, Any]
    shared_with_tenant: bool
    is_default: bool
    version: int
    owner_user_id: UUID
    mine: bool


class SavedViewListResponse(BaseModel):
    """Views the caller can open."""

    views: list[SavedViewResponse]


class DeletedSavedViewResponse(BaseModel):
    """The view that was removed. The idempotency gate stores this body and replays it."""

    deleted: UUID


class FxPolicyBody(BaseModel):
    """Set or clear the reporting currency. Send the version you last read."""

    reporting_currency: str | None = None
    expected_version: int = Field(ge=0)


class FxRateBody(BaseModel):
    """Append one quote. It does not change quotes already stored."""

    from_currency: str
    to_currency: str
    rate: Decimal
    effective_on: date


class FxRateResponse(BaseModel):
    """One stored quote."""

    id: UUID
    from_currency: str
    to_currency: str
    rate: Decimal
    effective_on: date


class FxPolicyResponse(BaseModel):
    """The reporting currency and every quote."""

    reporting_currency: str | None
    version: int
    rates: list[FxRateResponse]


class TemplateRow(BaseModel):
    """One override inside a configuration file."""

    key: str
    level: str
    subject: str
    value: Any
    expected_version: int | None = None


class TemplateFile(BaseModel):
    """Configuration export. Omit ``tenant_id`` to use the file as a template in another organization."""

    kind: str = "insights-configuration"
    format_version: int = 1
    tenant_id: UUID | None = None
    overrides: list[TemplateRow]


class ImportResult(BaseModel):
    """How many rows were written. A failure writes none of them."""

    applied: int


class CsvFile(BaseModel):
    """CSV text for the same figures the screen received, under ``insights.export``."""

    filename: str
    csv: str
    rows: int


def _view(row: Any, user_id: UUID) -> SavedViewResponse:
    return SavedViewResponse(
        id=row.id,
        name=row.name,
        route=row.route,
        params=row.params,
        shared_with_tenant=row.shared_with_tenant,
        is_default=row.is_default,
        version=row.version,
        owner_user_id=row.owner_user_id,
        mine=row.owner_user_id == user_id,
    )


@router.get("/saved-views", response_model=SavedViewListResponse)
def list_saved_views(
    context: Context,
    handler: Annotated[ListSavedViewsHandler, Depends(get_insights_saved_view_list_handler)],
) -> SavedViewListResponse:
    """Views you saved, and views an administrator shared with the organization."""
    rows = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id)
    return SavedViewListResponse(views=[_view(row, context.user_id) for row in rows])


@router.post("/saved-views", response_model=SavedViewResponse)
def save_saved_view(
    body: SavedViewBody,
    context: Context,
    handler: Annotated[SaveSavedViewHandler, Depends(get_insights_saved_view_save_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SavedViewResponse | JSONResponse:
    """Save the current filters under a name. The same name replaces your previous view."""

    def execute() -> tuple[int, SavedViewResponse]:
        saved = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=SaveViewCommand(
                name=body.name,
                route=body.route,
                params=body.params,
                shared_with_tenant=body.shared_with_tenant,
                is_default=body.is_default,
            ),
        )
        return status.HTTP_200_OK, _view(saved, context.user_id)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.put("/saved-views/{view_id}", response_model=SavedViewResponse)
def update_saved_view(  # pylint: disable=too-many-positional-arguments
    view_id: UUID,
    body: SavedViewBody,
    expected_version: Annotated[int, Query(ge=1)],
    context: Context,
    handler: Annotated[UpdateSavedViewHandler, Depends(get_insights_saved_view_update_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SavedViewResponse | JSONResponse:
    """Replace a view you own."""

    def execute() -> tuple[int, SavedViewResponse]:
        saved = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=UpdateViewCommand(
                view_id=view_id,
                name=body.name,
                route=body.route,
                params=body.params,
                shared_with_tenant=body.shared_with_tenant,
                is_default=body.is_default,
                expected_version=expected_version,
            ),
        )
        return status.HTTP_200_OK, _view(saved, context.user_id)

    return gate.run(
        payload={"view_id": str(view_id), "expected_version": expected_version, **body.model_dump(mode="json")},
        execute=execute,
    )


@router.delete("/saved-views/{view_id}", response_model=DeletedSavedViewResponse)
def delete_saved_view(
    view_id: UUID,
    expected_version: Annotated[int, Query(ge=1)],
    context: Context,
    handler: Annotated[DeleteSavedViewHandler, Depends(get_insights_saved_view_delete_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> DeletedSavedViewResponse | JSONResponse:
    """Remove a view you own."""

    def execute() -> tuple[int, DeletedSavedViewResponse]:
        handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            view_id=view_id,
            expected_version=expected_version,
        )
        return status.HTTP_200_OK, DeletedSavedViewResponse(deleted=view_id)

    return gate.run(payload={"view_id": str(view_id), "expected_version": expected_version}, execute=execute)


@router.get("/fx", response_model=FxPolicyResponse)
def read_fx(
    context: Context,
    handler: Annotated[FxPolicyHandler, Depends(get_insights_fx_handler)],
) -> FxPolicyResponse:
    """The reporting currency and the quotes an administrator has entered."""
    policy, rates = handler.read(tenant_id=context.tenant_id, user_id=context.user_id)
    return FxPolicyResponse(
        reporting_currency=policy.reporting_currency,
        version=policy.version,
        rates=[
            FxRateResponse(
                id=row.id,
                from_currency=row.from_currency,
                to_currency=row.to_currency,
                rate=row.rate,
                effective_on=row.effective_on,
            )
            for row in rates
        ],
    )


@router.put("/fx/policy", response_model=FxPolicyResponse)
def save_fx_policy(
    body: FxPolicyBody,
    context: Context,
    handler: Annotated[FxPolicyHandler, Depends(get_insights_fx_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> FxPolicyResponse | JSONResponse:
    """Set the currency Insights can convert into. Clearing it leaves every total in its own currency."""

    def execute() -> tuple[int, FxPolicyResponse]:
        policy = handler.save_policy(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            reporting_currency=body.reporting_currency,
            expected_version=body.expected_version,
        )
        _policy, rates = handler.read(tenant_id=context.tenant_id, user_id=context.user_id)
        return status.HTTP_200_OK, FxPolicyResponse(
            reporting_currency=policy.reporting_currency,
            version=policy.version,
            rates=[
                FxRateResponse(
                    id=row.id,
                    from_currency=row.from_currency,
                    to_currency=row.to_currency,
                    rate=row.rate,
                    effective_on=row.effective_on,
                )
                for row in rates
            ],
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/fx/rates", response_model=FxRateResponse, status_code=status.HTTP_201_CREATED)
def append_fx_rate(
    body: FxRateBody,
    context: Context,
    handler: Annotated[FxPolicyHandler, Depends(get_insights_fx_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> FxRateResponse | JSONResponse:
    """Append a quote. Receipt costs already stored are left unchanged."""

    def execute() -> tuple[int, FxRateResponse]:
        saved = handler.append_rate(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            from_currency=body.from_currency,
            to_currency=body.to_currency,
            rate=body.rate,
            effective_on=body.effective_on,
        )
        return status.HTTP_201_CREATED, FxRateResponse(
            id=saved.id,
            from_currency=saved.from_currency,
            to_currency=saved.to_currency,
            rate=saved.rate,
            effective_on=saved.effective_on,
        )

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get("/settings/export", response_model=TemplateFile, deprecated=True)
def export_configuration(
    context: Context,
    handler: Annotated[ExportConfigurationHandler, Depends(get_insights_export_configuration_handler)],
) -> TemplateFile:
    """Sync settings export (deprecated). Prefer ``POST /v1/insights/jobs/export/export_settings``."""
    template = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id)
    return TemplateFile(
        tenant_id=template.tenant_id,
        overrides=[
            TemplateRow(
                key=row.key,
                level=row.level,
                subject=row.subject,
                value=row.value,
                expected_version=row.version,
            )
            for row in template.overrides
        ],
    )


@router.post("/settings/import", response_model=ImportResult, deprecated=True)
def import_configuration(
    body: TemplateFile,
    context: Context,
    handler: Annotated[ImportConfigurationHandler, Depends(get_insights_import_configuration_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ImportResult | JSONResponse:
    """Sync settings import (deprecated). Prefer ``POST /v1/insights/jobs/import/settings``."""

    def execute() -> tuple[int, ImportResult]:
        applied = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            file_tenant_id=body.tenant_id,
            overrides=tuple(
                TemplateOverride(
                    key=row.key,
                    level=row.level,
                    subject=row.subject,
                    value=row.value,
                    expected_version=row.expected_version,
                )
                for row in body.overrides
            ),
        )
        return status.HTTP_200_OK, ImportResult(applied=applied)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


def _require_export(session: Session, context: AuthContext) -> None:
    grants = SqlAlchemySiteRoleGrantRepository(session)
    rows = grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
    stored = grants.stored_permissions(tenant_id=context.tenant_id)
    if not holds_permission(rows, INSIGHTS_EXPORT, stored=stored):
        raise AuthorizationError(
            message="Exporting Insights needs the insights.export permission",
            details={"permission": INSIGHTS_EXPORT},
        )


def _export(
    *,
    name: str,
    payload: BaseModel,
    context: AuthContext,
    session: Session,
    command: Any,
) -> CsvFile:
    _require_export(session, context)
    body = to_csv(payload.model_dump(mode="json", exclude_none=True))
    count = row_count(body)
    emit_outbox(
        session,
        tenant_id=context.tenant_id,
        event_type="insights.exported",
        aggregate_type="insights_export",
        aggregate_id=context.user_id,
        payload={
            "actor_user_id": str(context.user_id),
            "name": name,
            "rows": count,
            "start": str(getattr(command, "start", "")),
            "end": str(getattr(command, "end", "")),
            "cost_visible": bool(getattr(getattr(payload, "meta", None), "cost_visible", False)),
        },
    )
    session.commit()
    return CsvFile(filename=f"{name}.csv", csv=body, rows=count)


def _invalid(exc: ValueError) -> InsightsInvalidQueryError:
    if isinstance(exc, InsightsInvalidQueryError):
        return exc
    return InsightsInvalidQueryError(str(exc))


@router.get("/overview/export", response_model=CsvFile, deprecated=True)
def export_overview(
    context: Context,
    command: Command,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    handler: Annotated[OverviewHandler, Depends(get_insights_overview_handler)],
) -> CsvFile:
    """CSV of the overview the caller is allowed to see."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return _export(
        name="insights-overview",
        payload=OverviewInsightsResponse.model_validate(result),
        context=context,
        session=session,
        command=command,
    )


@router.get("/stock/export", response_model=CsvFile, deprecated=True)
def export_stock(
    context: Context,
    command: Command,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    handler: Annotated[StockHandler, Depends(get_insights_stock_handler)],
) -> CsvFile:
    """CSV of the stock table the caller is allowed to see."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return _export(
        name="insights-stock",
        payload=StockInsightsResponse.model_validate(result),
        context=context,
        session=session,
        command=command,
    )


@router.get("/waste/export", response_model=CsvFile, deprecated=True)
def export_waste(
    context: Context,
    command: Command,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    handler: Annotated[WasteHandler, Depends(get_insights_waste_handler)],
) -> CsvFile:
    """CSV of the waste table the caller is allowed to see."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return _export(
        name="insights-waste",
        payload=WasteInsightsResponse.model_validate(result),
        context=context,
        session=session,
        command=command,
    )


@router.get("/purchasing/export", response_model=CsvFile, deprecated=True)
def export_purchasing(
    context: Context,
    command: Command,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    handler: Annotated[PurchasingHandler, Depends(get_insights_purchasing_handler)],
) -> CsvFile:
    """CSV of the purchasing table the caller is allowed to see."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return _export(
        name="insights-purchasing",
        payload=PurchasingInsightsResponse.model_validate(result),
        context=context,
        session=session,
        command=command,
    )


@router.get("/purchasing/monthly/export", response_model=CsvFile, deprecated=True)
def export_monthly(
    context: Context,
    command: Command,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    handler: Annotated[PurchasingMonthlyHandler, Depends(get_insights_purchasing_monthly_handler)],
) -> CsvFile:
    """CSV of the monthly purchasing table. Money columns follow ``insights.cost.view``."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return _export(
        name="insights-monthly",
        payload=MonthlyPurchasingResponse.model_validate(result),
        context=context,
        session=session,
        command=command,
    )


@router.get("/expiry/export", response_model=CsvFile, deprecated=True)
def export_expiry(
    context: Context,
    command: Command,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    handler: Annotated[ExpiryHandler, Depends(get_insights_expiry_handler)],
) -> CsvFile:
    """CSV of the expiry table the caller is allowed to see."""
    try:
        result = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, command=command)
    except ValueError as exc:
        raise _invalid(exc) from exc
    return _export(
        name="insights-expiry",
        payload=ExpiryInsightsResponse.model_validate(result),
        context=context,
        session=session,
        command=command,
    )
