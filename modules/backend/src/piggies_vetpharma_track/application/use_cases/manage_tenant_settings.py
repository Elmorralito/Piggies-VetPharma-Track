"""Tenant settings use cases (feature toggles + count policy)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from piggies_vetpharma_track.application.ports.session_store import SessionStore
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.tenant_settings_repository import (
    TenantSettings,
    TenantSettingsRepository,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin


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
    receipt_iva_rate_percent: Decimal | None = None
    receipt_retention_rate_percent: Decimal | None = None
    receipt_other_deduction_rate_percent: Decimal | None = None


class UpdateTenantSettingsHandler:
    """Persist tenant feature toggles for a tenant_admin."""

    def __init__(
        self,
        *,
        settings: TenantSettingsRepository,
        grants: SiteRoleGrantRepository,
        sessions: SessionStore,
        uow: UnitOfWork,
    ) -> None:
        self._settings = settings
        self._grants = grants
        self._sessions = sessions
        self._uow = uow

    def handle(self, context: AuthContext, command: UpdateTenantSettingsCommand) -> TenantSettings:
        """Persist settings; invalidate idle gate cache when idle policy changes."""
        live = self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        assert_is_tenant_admin(live)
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
                receipt_iva_rate_percent=command.receipt_iva_rate_percent,
                receipt_retention_rate_percent=command.receipt_retention_rate_percent,
                receipt_other_deduction_rate_percent=command.receipt_other_deduction_rate_percent,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        if command.session_idle_timeout_minutes is not None:
            self._sessions.invalidate_tenant_idle_policy(tenant_id=context.tenant_id)
        return result
