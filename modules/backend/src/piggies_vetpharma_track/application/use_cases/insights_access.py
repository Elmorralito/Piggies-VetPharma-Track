"""Who may read Insights, and over what horizon. Reloaded from the database on every request."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.insights_config import InsightsConfigRepository
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.tenant_settings_repository import (
    TenantSettings,
    TenantSettingsRepository,
)
from piggies_vetpharma_track.domain.configuration import EffectiveSettings
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import INSIGHTS_COST_VIEW, INSIGHTS_VIEW
from piggies_vetpharma_track.domain.insights import (
    BALANCE_READ_ROLES,
    ResolvedScope,
    ScopeRule,
    holds_permission,
    insights_site_scope,
    resolve_scope,
)
from piggies_vetpharma_track.domain.insights.scope import DIMENSION_BARN
from piggies_vetpharma_track.domain.search.scope import SiteScope


@dataclass(frozen=True, slots=True)
class ScopeSummary:
    """What the caller is looking at, so a screen can say "Viewing: Site North · Medical products".

    A count of ``None`` means that dimension is not narrowed.
    """

    mode: str
    sites: int | None
    barns: int | None
    items: int | None
    item_classes: tuple[str, ...] | None
    suppliers: int | None
    empty: bool


@dataclass(frozen=True, slots=True)
class InsightsAccess:  # pylint: disable=too-many-instance-attributes
    """The caller's resolved horizon, money visibility, settings, and tenant feature flags."""

    mode: str
    scope: ResolvedScope
    can_see_cost: bool
    settings: EffectiveSettings
    compliance_enabled: bool
    granularity: str = "month"
    replenishment_enabled: bool = False
    consume_module_enabled: bool = True
    dashboard_purchasing_enabled: bool = True
    dashboard_monthly_enabled: bool = True
    dashboard_stock_enabled: bool = True
    dashboard_waste_enabled: bool = True
    dashboard_balance_enabled: bool = True
    dashboard_deep_analysis_enabled: bool = True

    @property
    def summary(self) -> ScopeSummary:
        """Counts for the response's ``scope`` block."""
        scope = self.scope

        def count(values: frozenset[UUID] | tuple[UUID, ...] | None) -> int | None:
            return None if values is None else len(values)

        return ScopeSummary(
            mode=self.mode,
            sites=count(scope.site_ids),
            barns=count(scope.barn_ids),
            items=count(scope.item_ids),
            item_classes=None if scope.item_classes is None else tuple(sorted(scope.item_classes)),
            suppliers=count(scope.supplier_ids),
            empty=scope.is_empty,
        )


def _barn_rule_ids(rules: tuple[ScopeRule, ...]) -> set[UUID]:
    ids: set[UUID] = set()
    for rule in rules:
        if rule.dimension != DIMENSION_BARN:
            continue
        try:
            ids.add(UUID(rule.value.strip()))
        except ValueError:
            continue
    return ids


class InsightsAccessResolver:
    """Combine live grants, the stored scope mode and rules, settings, and tenant flags."""

    def __init__(
        self,
        *,
        grants: SiteRoleGrantRepository,
        config: InsightsConfigRepository,
        tenant_settings: TenantSettingsRepository,
    ) -> None:
        self._grants = grants
        self._config = config
        self._tenant_settings = tenant_settings

    def resolve(self, *, tenant_id: UUID, user_id: UUID) -> InsightsAccess:
        """Raise ``AuthorizationError`` unless the caller holds ``insights.view`` through a live grant."""
        grants = self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id)
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        if not holds_permission(grants, INSIGHTS_VIEW, stored=stored):
            raise AuthorizationError(
                message="Insights requires the insights.view permission",
                details={"permission": INSIGHTS_VIEW},
            )
        return self._access(
            tenant_id=tenant_id,
            user_id=user_id,
            grant_scope=insights_site_scope(grants, permissions=(INSIGHTS_VIEW,), stored=stored),
            can_see_cost=holds_permission(grants, INSIGHTS_COST_VIEW, stored=stored),
        )

    def resolve_balance(self, *, tenant_id: UUID, user_id: UUID) -> InsightsAccess:
        """The horizon for the stock-balance (tracking) reads.

        The base is every site where the caller holds a Balance role or ``insights.view``.
        The stored mode and rules then apply exactly as they do for Insights. No permission
        is required up front: an empty horizon simply reads nothing.
        """
        grants = self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id)
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        return self._access(
            tenant_id=tenant_id,
            user_id=user_id,
            grant_scope=insights_site_scope(
                grants, permissions=(INSIGHTS_VIEW,), roles=BALANCE_READ_ROLES, stored=stored
            ),
            can_see_cost=False,
        )

    def _access(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        grant_scope: SiteScope,
        can_see_cost: bool,
    ) -> InsightsAccess:
        user_scope = self._config.user_scope(tenant_id=tenant_id, user_id=user_id)
        barn_sites = self._config.barn_sites(tenant_id=tenant_id, barn_ids=_barn_rule_ids(user_scope.rules))
        scope = resolve_scope(
            mode=user_scope.mode,
            grant_scope=grant_scope,
            rules=user_scope.rules,
            barn_sites=barn_sites,
        )
        policy = self._tenant_settings.get(tenant_id=tenant_id)
        settings = EffectiveSettings(
            self._config.overrides(tenant_id=tenant_id),
            tenant_values={**self._config.tenant_values(tenant_id=tenant_id), **tenant_managed_values(policy)},
        )
        cost_enabled = bool(settings.value("insights_cost_enabled"))
        return InsightsAccess(
            mode=user_scope.mode,
            scope=scope,
            can_see_cost=cost_enabled and can_see_cost,
            settings=settings,
            compliance_enabled=policy.compliance_module_enabled,
            granularity=policy.tracking_granularity,
            replenishment_enabled=policy.replenishment_module_enabled,
            consume_module_enabled=policy.consume_module_enabled,
            dashboard_purchasing_enabled=policy.dashboard_purchasing_enabled,
            dashboard_monthly_enabled=policy.dashboard_monthly_enabled,
            dashboard_stock_enabled=policy.dashboard_stock_enabled,
            dashboard_waste_enabled=policy.dashboard_waste_enabled,
            dashboard_balance_enabled=policy.dashboard_balance_enabled,
            dashboard_deep_analysis_enabled=policy.dashboard_deep_analysis_enabled,
        )


def tenant_managed_values(policy: TenantSettings) -> dict[str, object]:
    """Catalog keys whose tenant-wide value is a column of the tenant settings row."""
    return {
        "tracking_lookback_periods": policy.tracking_lookback_periods,
        "tracking_tolerance_mode": policy.tracking_tolerance_mode,
        "tracking_tolerance_value": policy.tracking_tolerance_value,
    }
