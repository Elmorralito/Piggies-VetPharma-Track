"""Insights administration routes: the settings catalog, setting overrides, and per-user data scope.

Reads and writes here are for the people who configure Insights, so they need
``insights.configure`` (settings) or ``insights.scope.assign`` (scope). Every
change is versioned: send the ``version`` you read back as ``expected_version``,
and a concurrent change comes back as ``409 STALE_VERSION`` instead of overwriting.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.use_cases.insights_admin import (
    GetInsightsDisplayConfigHandler,
    GetInsightsScopeHandler,
    ListInsightsAuditHandler,
    ListInsightsSettingsHandler,
    ReplaceInsightsScopeHandler,
    ReplaceScopeCommand,
    RevokeInsightsOverrideHandler,
    RevokeOverrideCommand,
    SaveInsightsOverrideHandler,
    SaveOverrideCommand,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_idempotency_gate,
    get_insights_audit_list_handler,
    get_insights_display_config_handler,
    get_insights_scope_get_handler,
    get_insights_scope_replace_handler,
    get_insights_settings_list_handler,
    get_insights_settings_revoke_handler,
    get_insights_settings_save_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.insights_admin import (
    AuditEventResponse,
    AuditListResponse,
    DisplayConfigResponse,
    OverrideResponse,
    ReplaceScopeRequest,
    SaveOverrideRequest,
    ScopeResponse,
    SettingResponse,
    SettingsResponse,
)

router = APIRouter(prefix="/v1/insights", tags=["insights-admin"])

Context = Annotated[AuthContext, Depends(get_auth_context)]


@router.get("/display-config", response_model=DisplayConfigResponse)
def display_config(
    context: Context,
    handler: Annotated[GetInsightsDisplayConfigHandler, Depends(get_insights_display_config_handler)],
) -> DisplayConfigResponse:
    """Landing routes and KPI card order for the signed-in tenant (any authenticated member)."""
    found = handler.handle(tenant_id=context.tenant_id)
    return DisplayConfigResponse(
        landing_route_by_role=found.landing_route_by_role,
        insights_kpi_cards=list(found.insights_kpi_cards),
        panel_kpi_cards=list(found.panel_kpi_cards),
    )


@router.get("/settings", response_model=SettingsResponse)
def list_settings(
    context: Context,
    handler: Annotated[ListInsightsSettingsHandler, Depends(get_insights_settings_list_handler)],
) -> SettingsResponse:
    """Every configurable setting with its limits, where it may be set, and the values stored for this tenant."""
    entries = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id)
    return SettingsResponse(settings=[SettingResponse.of(entry) for entry in entries])


@router.put("/settings/overrides", response_model=OverrideResponse)
def save_override(
    body: SaveOverrideRequest,
    context: Context,
    handler: Annotated[SaveInsightsOverrideHandler, Depends(get_insights_settings_save_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> OverrideResponse | JSONResponse:
    """Create a value (omit ``expected_version``) or replace one at its current version."""

    def execute() -> tuple[int, OverrideResponse]:
        saved = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=SaveOverrideCommand(
                key=body.key,
                level=body.level,
                subject=body.subject,
                value=body.value,
                expected_version=body.expected_version,
            ),
        )
        return status.HTTP_200_OK, OverrideResponse.of(saved)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get("/settings/audit", response_model=AuditListResponse)
def list_audit(
    context: Context,
    handler: Annotated[ListInsightsAuditHandler, Depends(get_insights_audit_list_handler)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditListResponse:
    """Recent settings, override, and scope changes with actor, time, and before/after values."""
    items = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, limit=limit)
    return AuditListResponse(items=[AuditEventResponse.of(entry) for entry in items])


@router.delete("/settings/overrides/{override_id}", response_model=OverrideResponse)
def revoke_override(
    override_id: UUID,
    expected_version: Annotated[int, Query(ge=1)],
    context: Context,
    handler: Annotated[RevokeInsightsOverrideHandler, Depends(get_insights_settings_revoke_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> OverrideResponse | JSONResponse:
    """Remove a stored value so the next level up applies again. Returns the value that was removed."""

    def execute() -> tuple[int, OverrideResponse]:
        revoked = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=RevokeOverrideCommand(override_id=override_id, expected_version=expected_version),
        )
        return status.HTTP_200_OK, OverrideResponse.of(revoked)

    return gate.run(payload={"override_id": str(override_id), "expected_version": expected_version}, execute=execute)


@router.get("/scope/{user_id}", response_model=ScopeResponse)
def get_scope(
    user_id: UUID,
    context: Context,
    handler: Annotated[GetInsightsScopeHandler, Depends(get_insights_scope_get_handler)],
) -> ScopeResponse:
    """A user's stored Insights horizon (mode, version, and rules)."""
    scope = handler.handle(tenant_id=context.tenant_id, user_id=context.user_id, target_user_id=user_id)
    return ScopeResponse.of(scope)


@router.put("/scope/{user_id}", response_model=ScopeResponse, status_code=status.HTTP_200_OK)
def replace_scope(
    user_id: UUID,
    body: ReplaceScopeRequest,
    context: Context,
    handler: Annotated[ReplaceInsightsScopeHandler, Depends(get_insights_scope_replace_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> ScopeResponse | JSONResponse:
    """Set a user's mode and the complete rule list. Rules only apply in ``restricted`` mode."""

    def execute() -> tuple[int, ScopeResponse]:
        scope = handler.handle(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            command=ReplaceScopeCommand(
                target_user_id=user_id,
                mode=body.mode,
                rules=tuple((rule.dimension, rule.value) for rule in body.rules),
                expected_version=body.expected_version,
            ),
        )
        return status.HTTP_200_OK, ScopeResponse.of(scope)

    return gate.run(payload={"user_id": str(user_id), **body.model_dump(mode="json")}, execute=execute)
