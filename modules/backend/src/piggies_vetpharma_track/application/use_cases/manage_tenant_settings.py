"""Tenant settings use cases (feature toggles + count policy)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.session_store import SessionStore
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.tenant_settings_repository import (
    TenantSettings,
    TenantSettingsRepository,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.ports.uom_catalog import UomCatalogRepository
from piggies_vetpharma_track.domain.feed_mill import MASS_TO_KG, FeedWeightUomInvalidError
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin, has_tenant_admin
from piggies_vetpharma_track.domain.identity.permissions import INSIGHTS_VIEW
from piggies_vetpharma_track.domain.insights import BALANCE_READ_ROLES, holds_permission


@dataclass(frozen=True, slots=True)
class GetTenantSettingsCommand:
    """Load tenant feature settings."""


class GetTenantSettingsHandler:
    """Any authenticated caller may read their tenant settings."""

    def __init__(self, *, settings: TenantSettingsRepository) -> None:
        self._settings = settings

    def handle(self, context: AuthContext, command: GetTenantSettingsCommand) -> TenantSettings:
        """function handle."""
        del command
        return self._settings.get(tenant_id=context.tenant_id)


@dataclass(frozen=True, slots=True)
class UpdateTenantSettingsCommand:  # pylint: disable=too-many-instance-attributes
    """Update tenant settings (tenant_admin only). Omit fields to leave unchanged."""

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
    count_variance_tolerance: Decimal | None = None
    count_approver_threshold: Decimal | None = None
    clear_count_approver_threshold: bool = False
    count_stale_days: int | None = None
    tracking_granularity: str | None = None
    tracking_lookback_periods: int | None = None
    tracking_tolerance_mode: str | None = None
    tracking_tolerance_value: Decimal | None = None
    default_locale: str | None = None
    session_idle_timeout_minutes: int | None = None
    feed_weight_uom: str | None = None
    receipt_iva_rate_percent: Decimal | None = None
    receipt_retention_rate_percent: Decimal | None = None
    receipt_other_deduction_rate_percent: Decimal | None = None
    receipt_status_row_tones: dict[str, str] | None = None
    po_status_tones: dict[str, str] | None = None
    correction_audit_field_tones: dict[str, str] | None = None
    procurement_status_highlight_mode: str | None = None
    dashboard_purchasing_enabled: bool | None = None
    dashboard_monthly_enabled: bool | None = None
    dashboard_stock_enabled: bool | None = None
    dashboard_waste_enabled: bool | None = None
    dashboard_balance_enabled: bool | None = None
    dashboard_deep_analysis_enabled: bool | None = None


def _tracking_fields_only(command: UpdateTenantSettingsCommand) -> bool:
    """True when the patch changes the balance window and nothing else."""
    tracking = (
        command.tracking_granularity,
        command.tracking_lookback_periods,
        command.tracking_tolerance_mode,
        command.tracking_tolerance_value,
    )
    others = (
        command.allow_access_requests,
        command.pen_bin_hierarchy_enabled,
        command.compliance_module_enabled,
        command.replenishment_module_enabled,
        command.transfers_module_enabled,
        command.ledger_module_enabled,
        command.feed_mill_module_enabled,
        command.consume_module_enabled,
        command.procurement_requests_enabled,
        command.procurement_orders_enabled,
        command.procurement_receive_enabled,
        command.fefo_consume_enabled,
        command.count_variance_tolerance,
        command.count_approver_threshold,
        command.count_stale_days,
        command.default_locale,
        command.session_idle_timeout_minutes,
        command.feed_weight_uom,
        command.receipt_iva_rate_percent,
        command.receipt_retention_rate_percent,
        command.receipt_other_deduction_rate_percent,
        command.receipt_status_row_tones,
        command.po_status_tones,
        command.correction_audit_field_tones,
        command.procurement_status_highlight_mode,
        command.dashboard_purchasing_enabled,
        command.dashboard_monthly_enabled,
        command.dashboard_stock_enabled,
        command.dashboard_waste_enabled,
        command.dashboard_balance_enabled,
        command.dashboard_deep_analysis_enabled,
    )
    others_unchanged = all(value is None for value in others) and not command.clear_count_approver_threshold
    return any(value is not None for value in tracking) and others_unchanged


class UpdateTenantSettingsHandler:
    """Persist tenant feature toggles.

    A balance-window-only patch is allowed for anyone who can read the balance
    report. Every other field stays limited to a tenant administrator.
    """

    def __init__(
        self,
        *,
        settings: TenantSettingsRepository,
        grants: SiteRoleGrantRepository,
        sessions: SessionStore,
        uow: UnitOfWork,
        uom_catalog: UomCatalogRepository | None = None,
    ) -> None:
        self._settings = settings
        self._grants = grants
        self._sessions = sessions
        self._uow = uow
        self._uom_catalog = uom_catalog

    def _validate_feed_weight_uom(self, *, tenant_id: UUID, code: str) -> str:
        cleaned = code.strip()
        if not cleaned:
            raise FeedWeightUomInvalidError(details={"feed_weight_uom": code})
        if self._uom_catalog is None:
            if cleaned not in MASS_TO_KG:
                raise FeedWeightUomInvalidError(details={"feed_weight_uom": code})
            return cleaned
        unit = self._uom_catalog.get_unit_by_code(tenant_id=tenant_id, code=cleaned)
        if unit is None:
            self._uom_catalog.seed_defaults(tenant_id=tenant_id)
            unit = self._uom_catalog.get_unit_by_code(tenant_id=tenant_id, code=cleaned)
        if unit is None or not unit.is_active or unit.type_code != "mass":
            raise FeedWeightUomInvalidError(
                details={
                    "feed_weight_uom": code,
                    "type_code": unit.type_code if unit is not None else None,
                },
            )
        return unit.code

    def handle(self, context: AuthContext, command: UpdateTenantSettingsCommand) -> TenantSettings:
        """Persist settings; invalidate idle gate cache when idle policy changes."""
        live = self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        if _tracking_fields_only(command):
            stored = self._grants.stored_permissions(tenant_id=context.tenant_id)
            report_reader = holds_permission(live, INSIGHTS_VIEW, stored=stored) or any(
                grant.role_code in BALANCE_READ_ROLES for grant in live
            )
            if not report_reader and not has_tenant_admin(live):
                assert_is_tenant_admin(live)
        else:
            assert_is_tenant_admin(live)
        feed_weight_uom: str | None = None
        if command.feed_weight_uom is not None:
            feed_weight_uom = self._validate_feed_weight_uom(
                tenant_id=context.tenant_id,
                code=command.feed_weight_uom,
            )
        try:
            result = self._settings.update(
                tenant_id=context.tenant_id,
                allow_access_requests=command.allow_access_requests,
                pen_bin_hierarchy_enabled=command.pen_bin_hierarchy_enabled,
                compliance_module_enabled=command.compliance_module_enabled,
                replenishment_module_enabled=command.replenishment_module_enabled,
                transfers_module_enabled=command.transfers_module_enabled,
                ledger_module_enabled=command.ledger_module_enabled,
                feed_mill_module_enabled=command.feed_mill_module_enabled,
                consume_module_enabled=command.consume_module_enabled,
                procurement_requests_enabled=command.procurement_requests_enabled,
                procurement_orders_enabled=command.procurement_orders_enabled,
                procurement_receive_enabled=command.procurement_receive_enabled,
                fefo_consume_enabled=command.fefo_consume_enabled,
                count_variance_tolerance=command.count_variance_tolerance,
                count_approver_threshold=command.count_approver_threshold,
                clear_count_approver_threshold=command.clear_count_approver_threshold,
                count_stale_days=command.count_stale_days,
                tracking_granularity=command.tracking_granularity,
                tracking_lookback_periods=command.tracking_lookback_periods,
                tracking_tolerance_mode=command.tracking_tolerance_mode,
                tracking_tolerance_value=command.tracking_tolerance_value,
                default_locale=command.default_locale,
                session_idle_timeout_minutes=command.session_idle_timeout_minutes,
                feed_weight_uom=feed_weight_uom,
                receipt_iva_rate_percent=command.receipt_iva_rate_percent,
                receipt_retention_rate_percent=command.receipt_retention_rate_percent,
                receipt_other_deduction_rate_percent=command.receipt_other_deduction_rate_percent,
                receipt_status_row_tones=command.receipt_status_row_tones,
                po_status_tones=command.po_status_tones,
                correction_audit_field_tones=command.correction_audit_field_tones,
                procurement_status_highlight_mode=command.procurement_status_highlight_mode,
                dashboard_purchasing_enabled=command.dashboard_purchasing_enabled,
                dashboard_monthly_enabled=command.dashboard_monthly_enabled,
                dashboard_stock_enabled=command.dashboard_stock_enabled,
                dashboard_waste_enabled=command.dashboard_waste_enabled,
                dashboard_balance_enabled=command.dashboard_balance_enabled,
                dashboard_deep_analysis_enabled=command.dashboard_deep_analysis_enabled,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        if command.session_idle_timeout_minutes is not None:
            self._sessions.invalidate_tenant_idle_policy(tenant_id=context.tenant_id)
        return result
