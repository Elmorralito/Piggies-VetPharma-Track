"""Port for tenant-level settings readable by the workbench."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TenantSettings:  # pylint: disable=too-many-instance-attributes
    """Tenant feature toggles and count policy knobs."""

    tenant_id: UUID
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
    tracking_granularity: str
    tracking_lookback_periods: int
    tracking_tolerance_mode: str
    tracking_tolerance_value: Decimal
    default_locale: str
    session_idle_timeout_minutes: int
    feed_weight_uom: str = "kg"
    receipt_iva_rate_percent: Decimal = Decimal("19")
    receipt_retention_rate_percent: Decimal = Decimal("0")
    receipt_other_deduction_rate_percent: Decimal = Decimal("0")
    receipt_status_row_tones: dict[str, str] | None = None
    po_status_tones: dict[str, str] | None = None
    correction_audit_field_tones: dict[str, str] | None = None
    procurement_status_highlight_mode: str = "chip"
    dashboard_purchasing_enabled: bool = True
    dashboard_monthly_enabled: bool = True
    dashboard_stock_enabled: bool = True
    dashboard_waste_enabled: bool = True
    dashboard_balance_enabled: bool = True
    dashboard_deep_analysis_enabled: bool = True


class TenantSettingsRepository(Protocol):
    """Load and update tenant settings."""

    def get(self, *, tenant_id: UUID) -> TenantSettings:
        """Return settings for the tenant."""

    def update(  # pylint: disable=too-many-arguments,too-many-locals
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
        """Persist any provided settings fields."""
