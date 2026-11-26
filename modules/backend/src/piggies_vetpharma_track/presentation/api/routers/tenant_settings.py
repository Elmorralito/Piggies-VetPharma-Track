"""Tenant settings HTTP routes."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettings
from piggies_vetpharma_track.application.use_cases.manage_tenant_settings import (
    GetTenantSettingsCommand,
    GetTenantSettingsHandler,
    UpdateTenantSettingsCommand,
    UpdateTenantSettingsHandler,
)
from piggies_vetpharma_track.domain.consumption_tracking import MAX_LOOKBACK_PERIODS, MIN_LOOKBACK_PERIODS
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.ledger.correction_audit_field_tones import (
    DEFAULT_CORRECTION_AUDIT_FIELD_TONES,
    normalize_correction_audit_field_tones,
)
from piggies_vetpharma_track.domain.procurement.po_status_tones import (
    DEFAULT_PO_STATUS_TONES,
    normalize_po_status_tones,
)
from piggies_vetpharma_track.domain.procurement.receipt_status_tones import (
    DEFAULT_RECEIPT_STATUS_ROW_TONES,
    normalize_receipt_status_row_tones,
)
from piggies_vetpharma_track.domain.procurement.status_highlight_mode import (
    PROCUREMENT_STATUS_HIGHLIGHT_MODES,
    normalize_procurement_status_highlight_mode,
)
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_idempotency_gate,
    get_tenant_settings_handler,
    get_update_tenant_settings_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate

router = APIRouter(prefix="/v1/tenant/settings", tags=["tenant-settings"])

TrackingGranularity = Literal["week", "month"]
TrackingToleranceMode = Literal["percent", "stddev"]
TenantLocale = Literal["en_US", "es_LATAM"]
ReceiptStatusTone = Literal["neutral", "info", "warn", "ok", "danger", "teal"]
ProcurementStatusHighlightMode = Literal["chip", "row", "none"]


class TenantSettingsResponse(BaseModel):
    """Tenant feature toggles and count policy."""

    allow_access_requests: bool
    pen_bin_hierarchy_enabled: bool
    compliance_module_enabled: bool
    replenishment_module_enabled: bool
    transfers_module_enabled: bool
    ledger_module_enabled: bool
    feed_mill_module_enabled: bool
    consume_module_enabled: bool
    procurement_requests_enabled: bool
    procurement_orders_enabled: bool
    procurement_receive_enabled: bool
    fefo_consume_enabled: bool
    count_variance_tolerance: Decimal
    count_approver_threshold: Decimal | None
    count_stale_days: int
    tracking_granularity: TrackingGranularity
    tracking_lookback_periods: int
    tracking_tolerance_mode: TrackingToleranceMode
    tracking_tolerance_value: Decimal
    default_locale: TenantLocale
    session_idle_timeout_minutes: int
    feed_weight_uom: str = "kg"
    receipt_iva_rate_percent: Decimal
    receipt_retention_rate_percent: Decimal
    receipt_other_deduction_rate_percent: Decimal
    receipt_status_row_tones: dict[str, ReceiptStatusTone]
    po_status_tones: dict[str, ReceiptStatusTone]
    correction_audit_field_tones: dict[str, ReceiptStatusTone]
    procurement_status_highlight_mode: ProcurementStatusHighlightMode
    dashboard_purchasing_enabled: bool
    dashboard_monthly_enabled: bool
    dashboard_stock_enabled: bool
    dashboard_waste_enabled: bool
    dashboard_balance_enabled: bool
    dashboard_deep_analysis_enabled: bool


class UpdateTenantSettingsRequest(BaseModel):
    """Partial update of tenant settings (omit fields to leave unchanged)."""

    allow_access_requests: bool | None = None
    pen_bin_hierarchy_enabled: bool | None = None
    compliance_module_enabled: bool | None = None
    replenishment_module_enabled: bool | None = None
    transfers_module_enabled: bool | None = None
    ledger_module_enabled: bool | None = None
    feed_mill_module_enabled: bool | None = None
    consume_module_enabled: bool | None = None
    procurement_requests_enabled: bool | None = None
    procurement_orders_enabled: bool | None = None
    procurement_receive_enabled: bool | None = None
    fefo_consume_enabled: bool | None = None
    count_variance_tolerance: Decimal | None = Field(default=None, ge=0)
    count_approver_threshold: Decimal | None = Field(default=None, ge=0)
    clear_count_approver_threshold: bool = False
    count_stale_days: int | None = Field(default=None, ge=1, le=365)
    tracking_granularity: TrackingGranularity | None = None
    tracking_lookback_periods: int | None = Field(
        default=None,
        ge=MIN_LOOKBACK_PERIODS,
        le=MAX_LOOKBACK_PERIODS,
    )
    tracking_tolerance_mode: TrackingToleranceMode | None = None
    tracking_tolerance_value: Decimal | None = Field(default=None, ge=0)
    default_locale: TenantLocale | None = None
    session_idle_timeout_minutes: int | None = Field(default=None, ge=5, le=240)
    feed_weight_uom: str | None = Field(default=None, min_length=1, max_length=32)
    receipt_iva_rate_percent: Decimal | None = Field(default=None, ge=0, le=100)
    receipt_retention_rate_percent: Decimal | None = Field(default=None, ge=0, le=100)
    receipt_other_deduction_rate_percent: Decimal | None = Field(default=None, ge=0, le=100)
    receipt_status_row_tones: dict[str, ReceiptStatusTone] | None = None
    po_status_tones: dict[str, ReceiptStatusTone] | None = None
    correction_audit_field_tones: dict[str, ReceiptStatusTone] | None = None
    procurement_status_highlight_mode: ProcurementStatusHighlightMode | None = None
    dashboard_purchasing_enabled: bool | None = None
    dashboard_monthly_enabled: bool | None = None
    dashboard_stock_enabled: bool | None = None
    dashboard_waste_enabled: bool | None = None
    dashboard_balance_enabled: bool | None = None
    dashboard_deep_analysis_enabled: bool | None = None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> UpdateTenantSettingsRequest:
        """Require at least one mutable settings field."""
        provided = (
            self.allow_access_requests,
            self.pen_bin_hierarchy_enabled,
            self.compliance_module_enabled,
            self.replenishment_module_enabled,
            self.transfers_module_enabled,
            self.ledger_module_enabled,
            self.feed_mill_module_enabled,
            self.consume_module_enabled,
            self.procurement_requests_enabled,
            self.procurement_orders_enabled,
            self.procurement_receive_enabled,
            self.fefo_consume_enabled,
            self.count_variance_tolerance,
            self.count_approver_threshold,
            self.count_stale_days,
            self.tracking_granularity,
            self.tracking_lookback_periods,
            self.tracking_tolerance_mode,
            self.tracking_tolerance_value,
            self.default_locale,
            self.session_idle_timeout_minutes,
            self.feed_weight_uom,
            self.receipt_iva_rate_percent,
            self.receipt_retention_rate_percent,
            self.receipt_other_deduction_rate_percent,
            self.receipt_status_row_tones,
            self.po_status_tones,
            self.correction_audit_field_tones,
            self.procurement_status_highlight_mode,
            self.dashboard_purchasing_enabled,
            self.dashboard_monthly_enabled,
            self.dashboard_stock_enabled,
            self.dashboard_waste_enabled,
            self.dashboard_balance_enabled,
            self.dashboard_deep_analysis_enabled,
        )
        if all(value is None for value in provided) and not self.clear_count_approver_threshold:
            msg = "Provide at least one settings field to update"
            raise ValueError(msg)
        if self.receipt_status_row_tones is not None:
            try:
                object.__setattr__(
                    self,
                    "receipt_status_row_tones",
                    normalize_receipt_status_row_tones(dict(self.receipt_status_row_tones)),
                )
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
        if self.po_status_tones is not None:
            try:
                object.__setattr__(
                    self,
                    "po_status_tones",
                    normalize_po_status_tones(dict(self.po_status_tones)),
                )
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
        if self.correction_audit_field_tones is not None:
            try:
                object.__setattr__(
                    self,
                    "correction_audit_field_tones",
                    normalize_correction_audit_field_tones(dict(self.correction_audit_field_tones)),
                )
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
        if (
            self.procurement_status_highlight_mode is not None
            and self.procurement_status_highlight_mode not in PROCUREMENT_STATUS_HIGHLIGHT_MODES
        ):
            raise ValueError(
                f"procurement_status_highlight_mode must be one of {', '.join(PROCUREMENT_STATUS_HIGHLIGHT_MODES)}"
            )
        return self


def _to_response(settings: TenantSettings) -> TenantSettingsResponse:
    receipt_tones = settings.receipt_status_row_tones or DEFAULT_RECEIPT_STATUS_ROW_TONES
    po_tones = settings.po_status_tones or DEFAULT_PO_STATUS_TONES
    audit_tones = settings.correction_audit_field_tones or DEFAULT_CORRECTION_AUDIT_FIELD_TONES
    highlight_mode = normalize_procurement_status_highlight_mode(settings.procurement_status_highlight_mode)
    return TenantSettingsResponse(
        allow_access_requests=settings.allow_access_requests,
        pen_bin_hierarchy_enabled=settings.pen_bin_hierarchy_enabled,
        compliance_module_enabled=settings.compliance_module_enabled,
        replenishment_module_enabled=settings.replenishment_module_enabled,
        transfers_module_enabled=settings.transfers_module_enabled,
        ledger_module_enabled=settings.ledger_module_enabled,
        feed_mill_module_enabled=settings.feed_mill_module_enabled,
        consume_module_enabled=settings.consume_module_enabled,
        procurement_requests_enabled=settings.procurement_requests_enabled,
        procurement_orders_enabled=settings.procurement_orders_enabled,
        procurement_receive_enabled=settings.procurement_receive_enabled,
        fefo_consume_enabled=settings.fefo_consume_enabled,
        count_variance_tolerance=settings.count_variance_tolerance,
        count_approver_threshold=settings.count_approver_threshold,
        count_stale_days=settings.count_stale_days,
        tracking_granularity=settings.tracking_granularity,  # type: ignore[arg-type]
        tracking_lookback_periods=settings.tracking_lookback_periods,
        tracking_tolerance_mode=settings.tracking_tolerance_mode,  # type: ignore[arg-type]
        tracking_tolerance_value=settings.tracking_tolerance_value,
        default_locale=settings.default_locale,  # type: ignore[arg-type]
        session_idle_timeout_minutes=settings.session_idle_timeout_minutes,
        feed_weight_uom=settings.feed_weight_uom,
        receipt_iva_rate_percent=settings.receipt_iva_rate_percent,
        receipt_retention_rate_percent=settings.receipt_retention_rate_percent,
        receipt_other_deduction_rate_percent=settings.receipt_other_deduction_rate_percent,
        receipt_status_row_tones=receipt_tones,  # type: ignore[arg-type]
        po_status_tones=po_tones,  # type: ignore[arg-type]
        correction_audit_field_tones=audit_tones,  # type: ignore[arg-type]
        procurement_status_highlight_mode=highlight_mode,  # type: ignore[arg-type]
        dashboard_purchasing_enabled=settings.dashboard_purchasing_enabled,
        dashboard_monthly_enabled=settings.dashboard_monthly_enabled,
        dashboard_stock_enabled=settings.dashboard_stock_enabled,
        dashboard_waste_enabled=settings.dashboard_waste_enabled,
        dashboard_balance_enabled=settings.dashboard_balance_enabled,
        dashboard_deep_analysis_enabled=settings.dashboard_deep_analysis_enabled,
    )


@router.get("", response_model=TenantSettingsResponse, status_code=status.HTTP_200_OK)
def get_tenant_settings(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetTenantSettingsHandler, Depends(get_tenant_settings_handler)],
) -> TenantSettingsResponse:
    """Return feature toggles for the caller's tenant."""
    settings = handler.handle(context, GetTenantSettingsCommand())
    return _to_response(settings)


@router.patch("", response_model=TenantSettingsResponse, status_code=status.HTTP_200_OK)
def update_tenant_settings(
    body: UpdateTenantSettingsRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateTenantSettingsHandler, Depends(get_update_tenant_settings_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> TenantSettingsResponse | JSONResponse:
    """Update feature toggles. Soft flags only — no data deletion.

    A patch that changes only the balance window is allowed for anyone who can
    read the balance report. Every other field requires a tenant administrator.
    """

    def execute() -> tuple[int, TenantSettingsResponse]:
        settings = handler.handle(
            context,
            UpdateTenantSettingsCommand(
                allow_access_requests=body.allow_access_requests,
                pen_bin_hierarchy_enabled=body.pen_bin_hierarchy_enabled,
                compliance_module_enabled=body.compliance_module_enabled,
                replenishment_module_enabled=body.replenishment_module_enabled,
                transfers_module_enabled=body.transfers_module_enabled,
                ledger_module_enabled=body.ledger_module_enabled,
                feed_mill_module_enabled=body.feed_mill_module_enabled,
                consume_module_enabled=body.consume_module_enabled,
                procurement_requests_enabled=body.procurement_requests_enabled,
                procurement_orders_enabled=body.procurement_orders_enabled,
                procurement_receive_enabled=body.procurement_receive_enabled,
                fefo_consume_enabled=body.fefo_consume_enabled,
                count_variance_tolerance=body.count_variance_tolerance,
                count_approver_threshold=body.count_approver_threshold,
                clear_count_approver_threshold=body.clear_count_approver_threshold,
                count_stale_days=body.count_stale_days,
                tracking_granularity=body.tracking_granularity,
                tracking_lookback_periods=body.tracking_lookback_periods,
                tracking_tolerance_mode=body.tracking_tolerance_mode,
                tracking_tolerance_value=body.tracking_tolerance_value,
                default_locale=body.default_locale,
                session_idle_timeout_minutes=body.session_idle_timeout_minutes,
                feed_weight_uom=body.feed_weight_uom,
                receipt_iva_rate_percent=body.receipt_iva_rate_percent,
                receipt_retention_rate_percent=body.receipt_retention_rate_percent,
                receipt_other_deduction_rate_percent=body.receipt_other_deduction_rate_percent,
                receipt_status_row_tones=(
                    None if body.receipt_status_row_tones is None else dict(body.receipt_status_row_tones)
                ),
                po_status_tones=(None if body.po_status_tones is None else dict(body.po_status_tones)),
                correction_audit_field_tones=(
                    None if body.correction_audit_field_tones is None else dict(body.correction_audit_field_tones)
                ),
                procurement_status_highlight_mode=body.procurement_status_highlight_mode,
                dashboard_purchasing_enabled=body.dashboard_purchasing_enabled,
                dashboard_monthly_enabled=body.dashboard_monthly_enabled,
                dashboard_stock_enabled=body.dashboard_stock_enabled,
                dashboard_waste_enabled=body.dashboard_waste_enabled,
                dashboard_balance_enabled=body.dashboard_balance_enabled,
                dashboard_deep_analysis_enabled=body.dashboard_deep_analysis_enabled,
            ),
        )
        return status.HTTP_200_OK, _to_response(settings)

    return gate.run(
        payload=body.model_dump(mode="json", exclude_none=True),
        execute=execute,
    )
