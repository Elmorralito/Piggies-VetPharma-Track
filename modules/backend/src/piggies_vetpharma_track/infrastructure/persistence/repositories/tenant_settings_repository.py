"""SQLAlchemy adapter for tenant settings."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettings
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.ledger.correction_audit_field_tones import (
    normalize_correction_audit_field_tones,
)
from piggies_vetpharma_track.domain.procurement.po_status_tones import normalize_po_status_tones
from piggies_vetpharma_track.domain.procurement.receipt_status_tones import (
    normalize_receipt_status_row_tones,
)
from piggies_vetpharma_track.domain.procurement.status_highlight_mode import (
    normalize_procurement_status_highlight_mode,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant


class SqlAlchemyTenantSettingsRepository:
    """Read/write ``tenant`` feature columns under RLS."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _load(self, *, tenant_id: UUID) -> Tenant:
        row = self._session.get(Tenant, tenant_id)
        if row is None:
            raise AuthorizationError(
                message="Tenant not found",
                details={"tenant_id": str(tenant_id)},
            )
        return row

    def _to_settings(self, row: Tenant) -> TenantSettings:
        return TenantSettings(
            tenant_id=row.id,
            allow_access_requests=bool(row.allow_access_requests),
            pen_bin_hierarchy_enabled=bool(row.pen_bin_hierarchy_enabled),
            compliance_module_enabled=bool(row.compliance_module_enabled),
            replenishment_module_enabled=bool(row.replenishment_module_enabled),
            transfers_module_enabled=bool(row.transfers_module_enabled),
            ledger_module_enabled=bool(row.ledger_module_enabled),
            feed_mill_module_enabled=bool(row.feed_mill_module_enabled),
            consume_module_enabled=bool(row.consume_module_enabled),
            procurement_requests_enabled=bool(row.procurement_requests_enabled),
            procurement_orders_enabled=bool(row.procurement_orders_enabled),
            procurement_receive_enabled=bool(row.procurement_receive_enabled),
            fefo_consume_enabled=bool(row.fefo_consume_enabled),
            count_variance_tolerance=Decimal(str(row.count_variance_tolerance)),
            count_approver_threshold=(
                Decimal(str(row.count_approver_threshold)) if row.count_approver_threshold is not None else None
            ),
            count_stale_days=int(row.count_stale_days),
            tracking_granularity=str(row.tracking_granularity),
            tracking_lookback_periods=int(row.tracking_lookback_periods),
            tracking_tolerance_mode=str(row.tracking_tolerance_mode),
            tracking_tolerance_value=Decimal(str(row.tracking_tolerance_value)),
            default_locale=str(row.default_locale),
            session_idle_timeout_minutes=int(row.session_idle_timeout_minutes),
            feed_weight_uom=str(row.feed_weight_uom),
            receipt_iva_rate_percent=Decimal(str(row.receipt_iva_rate_percent)),
            receipt_retention_rate_percent=Decimal(str(row.receipt_retention_rate_percent)),
            receipt_other_deduction_rate_percent=Decimal(str(row.receipt_other_deduction_rate_percent)),
            receipt_status_row_tones=normalize_receipt_status_row_tones(row.receipt_status_row_tones or {}),
            po_status_tones=normalize_po_status_tones(row.po_status_tones or {}),
            correction_audit_field_tones=normalize_correction_audit_field_tones(row.correction_audit_field_tones or {}),
            procurement_status_highlight_mode=normalize_procurement_status_highlight_mode(
                row.procurement_status_highlight_mode
            ),
            dashboard_purchasing_enabled=bool(row.dashboard_purchasing_enabled),
            dashboard_monthly_enabled=bool(row.dashboard_monthly_enabled),
            dashboard_stock_enabled=bool(row.dashboard_stock_enabled),
            dashboard_waste_enabled=bool(row.dashboard_waste_enabled),
            dashboard_balance_enabled=bool(row.dashboard_balance_enabled),
            dashboard_deep_analysis_enabled=bool(row.dashboard_deep_analysis_enabled),
        )

    def get(self, *, tenant_id: UUID) -> TenantSettings:
        """function get."""
        return self._to_settings(self._load(tenant_id=tenant_id))

    def update(  # pylint: disable=too-many-arguments,too-many-locals,too-many-branches,too-many-statements
        self,
        *,
        tenant_id: UUID,
        allow_access_requests: bool | None = None,
        pen_bin_hierarchy_enabled: bool | None = None,
        compliance_module_enabled: bool | None = None,
        replenishment_module_enabled: bool | None = None,
        transfers_module_enabled: bool | None = None,
        ledger_module_enabled: bool | None = None,
        feed_mill_module_enabled: bool | None = None,
        consume_module_enabled: bool | None = None,
        procurement_requests_enabled: bool | None = None,
        procurement_orders_enabled: bool | None = None,
        procurement_receive_enabled: bool | None = None,
        fefo_consume_enabled: bool | None = None,
        count_variance_tolerance: Decimal | None = None,
        count_approver_threshold: Decimal | None = None,
        clear_count_approver_threshold: bool = False,
        count_stale_days: int | None = None,
        tracking_granularity: str | None = None,
        tracking_lookback_periods: int | None = None,
        tracking_tolerance_mode: str | None = None,
        tracking_tolerance_value: Decimal | None = None,
        default_locale: str | None = None,
        session_idle_timeout_minutes: int | None = None,
        feed_weight_uom: str | None = None,
        receipt_iva_rate_percent: Decimal | None = None,
        receipt_retention_rate_percent: Decimal | None = None,
        receipt_other_deduction_rate_percent: Decimal | None = None,
        receipt_status_row_tones: dict[str, str] | None = None,
        po_status_tones: dict[str, str] | None = None,
        correction_audit_field_tones: dict[str, str] | None = None,
        procurement_status_highlight_mode: str | None = None,
        dashboard_purchasing_enabled: bool | None = None,
        dashboard_monthly_enabled: bool | None = None,
        dashboard_stock_enabled: bool | None = None,
        dashboard_waste_enabled: bool | None = None,
        dashboard_balance_enabled: bool | None = None,
        dashboard_deep_analysis_enabled: bool | None = None,
    ) -> TenantSettings:
        """function update."""
        row = self._load(tenant_id=tenant_id)
        if allow_access_requests is not None:
            row.allow_access_requests = allow_access_requests
        if pen_bin_hierarchy_enabled is not None:
            row.pen_bin_hierarchy_enabled = pen_bin_hierarchy_enabled
        if compliance_module_enabled is not None:
            row.compliance_module_enabled = compliance_module_enabled
        if replenishment_module_enabled is not None:
            row.replenishment_module_enabled = replenishment_module_enabled
        if transfers_module_enabled is not None:
            row.transfers_module_enabled = transfers_module_enabled
        if ledger_module_enabled is not None:
            row.ledger_module_enabled = ledger_module_enabled
        if feed_mill_module_enabled is not None:
            row.feed_mill_module_enabled = feed_mill_module_enabled
        if consume_module_enabled is not None:
            row.consume_module_enabled = consume_module_enabled
        if procurement_requests_enabled is not None:
            row.procurement_requests_enabled = procurement_requests_enabled
        if procurement_orders_enabled is not None:
            row.procurement_orders_enabled = procurement_orders_enabled
        if procurement_receive_enabled is not None:
            row.procurement_receive_enabled = procurement_receive_enabled
        if fefo_consume_enabled is not None:
            row.fefo_consume_enabled = fefo_consume_enabled
        if count_variance_tolerance is not None:
            row.count_variance_tolerance = count_variance_tolerance
        if clear_count_approver_threshold:
            row.count_approver_threshold = None
        elif count_approver_threshold is not None:
            row.count_approver_threshold = count_approver_threshold
        if count_stale_days is not None:
            row.count_stale_days = count_stale_days
        if tracking_granularity is not None:
            row.tracking_granularity = tracking_granularity
        if tracking_lookback_periods is not None:
            row.tracking_lookback_periods = tracking_lookback_periods
        if tracking_tolerance_mode is not None:
            row.tracking_tolerance_mode = tracking_tolerance_mode
        if tracking_tolerance_value is not None:
            row.tracking_tolerance_value = tracking_tolerance_value
        if default_locale is not None:
            row.default_locale = default_locale
        if session_idle_timeout_minutes is not None:
            row.session_idle_timeout_minutes = session_idle_timeout_minutes
        if feed_weight_uom is not None:
            row.feed_weight_uom = feed_weight_uom.strip()
        if receipt_iva_rate_percent is not None:
            row.receipt_iva_rate_percent = receipt_iva_rate_percent
        if receipt_retention_rate_percent is not None:
            row.receipt_retention_rate_percent = receipt_retention_rate_percent
        if receipt_other_deduction_rate_percent is not None:
            row.receipt_other_deduction_rate_percent = receipt_other_deduction_rate_percent
        if receipt_status_row_tones is not None:
            row.receipt_status_row_tones = normalize_receipt_status_row_tones(receipt_status_row_tones)
        if po_status_tones is not None:
            row.po_status_tones = normalize_po_status_tones(po_status_tones)
        if correction_audit_field_tones is not None:
            row.correction_audit_field_tones = normalize_correction_audit_field_tones(correction_audit_field_tones)
        if procurement_status_highlight_mode is not None:
            row.procurement_status_highlight_mode = normalize_procurement_status_highlight_mode(
                procurement_status_highlight_mode
            )
        if dashboard_purchasing_enabled is not None:
            row.dashboard_purchasing_enabled = dashboard_purchasing_enabled
        if dashboard_monthly_enabled is not None:
            row.dashboard_monthly_enabled = dashboard_monthly_enabled
        if dashboard_stock_enabled is not None:
            row.dashboard_stock_enabled = dashboard_stock_enabled
        if dashboard_waste_enabled is not None:
            row.dashboard_waste_enabled = dashboard_waste_enabled
        if dashboard_balance_enabled is not None:
            row.dashboard_balance_enabled = dashboard_balance_enabled
        if dashboard_deep_analysis_enabled is not None:
            row.dashboard_deep_analysis_enabled = dashboard_deep_analysis_enabled
        self._session.flush()
        return self._to_settings(row)
