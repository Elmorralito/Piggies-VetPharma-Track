"""Administer Insights: the settings catalog and its overrides, and each user's data horizon.

Every write checks a live permission (``insights.configure`` or ``insights.scope.assign``),
validates against the catalog and the tenant's own data, and commits one versioned row
change. A stale ``expected_version`` is a conflict, never a silent overwrite.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.insights_admin import (
    AuditEntry,
    InsightsAdminRepository,
    StoredOverride,
    StoredScope,
)
from piggies_vetpharma_track.application.ports.insights_config import InsightsConfigRepository
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.insights_access import tenant_managed_values
from piggies_vetpharma_track.domain.catalog import ITEM_CLASSES
from piggies_vetpharma_track.domain.configuration import (
    LEVEL_ITEM,
    LEVEL_SITE,
    LEVEL_TENANT,
    SETTINGS,
    EffectiveSettings,
    SettingSpec,
    validate_override_level,
    validate_subject,
    validate_value,
)
from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import INSIGHTS_CONFIGURE, INSIGHTS_SCOPE_ASSIGN
from piggies_vetpharma_track.domain.insights import (
    DIMENSION_ITEM,
    DIMENSION_ITEM_CLASS,
    DIMENSION_SITE,
    SCOPE_DIMENSIONS,
    SCOPE_MODE_RESTRICTED,
    SCOPE_MODE_TENANT,
    SCOPE_MODES,
    InsightsConfigInvalidError,
    InsightsConfigNotFoundError,
    InsightsFeatureDisabledError,
    ScopeRule,
    holds_permission,
)

EXPIRY_SETTING_KEYS = frozenset({"expiry_buckets_days", "expiry_scan_within_days", "expiry_include_feed"})


class _Admin:
    """Shared permission check and transaction handling."""

    def __init__(
        self,
        *,
        repo: InsightsAdminRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
        tenant_settings: TenantSettingsRepository,
    ) -> None:
        self._repo = repo
        self._grants = grants
        self._uow = uow
        self._tenant_settings = tenant_settings

    def _require(self, *, tenant_id: UUID, user_id: UUID, permission: str) -> tuple[SiteRoleGrant, ...]:
        grants = tuple(self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id))
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        if not holds_permission(grants, permission, stored=stored):
            raise AuthorizationError(
                message=f"This needs the {permission} permission", details={"permission": permission}
            )
        return grants

    def _refuse_expiry_when_compliance_off(self, *, tenant_id: UUID, key: str) -> None:
        if key not in EXPIRY_SETTING_KEYS:
            return
        policy = self._tenant_settings.get(tenant_id=tenant_id)
        if policy.compliance_module_enabled:
            return
        raise InsightsFeatureDisabledError(
            message="Expiry settings need the compliance module",
            details={"feature": "compliance_module_enabled"},
        )


# --------------------------------------------------------------------- display config


@dataclass(frozen=True, slots=True)
class InsightsDisplayConfig:
    """Tenant-wide landing and KPI strip inputs every signed-in user may read."""

    landing_route_by_role: dict[str, str]
    insights_kpi_cards: tuple[str, ...]
    panel_kpi_cards: tuple[str, ...]


class GetInsightsDisplayConfigHandler:
    """Effective landing map and KPI catalogs (no configure permission required)."""

    def __init__(
        self,
        *,
        config: InsightsConfigRepository,
        tenant_settings: TenantSettingsRepository,
    ) -> None:
        self._config = config
        self._tenant_settings = tenant_settings

    def handle(self, *, tenant_id: UUID) -> InsightsDisplayConfig:
        """Resolve the three display keys through EffectiveSettings."""
        policy = self._tenant_settings.get(tenant_id=tenant_id)
        settings = EffectiveSettings(
            self._config.overrides(tenant_id=tenant_id),
            tenant_values={**self._config.tenant_values(tenant_id=tenant_id), **tenant_managed_values(policy)},
        )
        landing = settings.value("landing_route_by_role")
        insights_cards = settings.value("insights_kpi_cards")
        panel_cards = settings.value("panel_kpi_cards")
        return InsightsDisplayConfig(
            landing_route_by_role=dict(landing) if isinstance(landing, dict) else {},
            insights_kpi_cards=tuple(insights_cards) if isinstance(insights_cards, (list, tuple)) else (),
            panel_kpi_cards=tuple(panel_cards) if isinstance(panel_cards, (list, tuple)) else (),
        )


# --------------------------------------------------------------------------- settings


@dataclass(frozen=True, slots=True)
class SettingEntry:
    """One catalog setting with its tenant-wide value and every narrower override."""

    spec: SettingSpec
    tenant: StoredOverride | None
    overrides: tuple[StoredOverride, ...]


class ListInsightsSettingsHandler(_Admin):
    """The catalog (what can be set, where, and within which limits) with the values currently stored."""

    def handle(self, *, tenant_id: UUID, user_id: UUID) -> tuple[SettingEntry, ...]:
        """Every catalog setting, in catalog order, with its stored values."""
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE)
        stored = self._repo.list_overrides(tenant_id=tenant_id)
        entries: list[SettingEntry] = []
        for key, spec in SETTINGS.items():
            mine = [row for row in stored if row.key == key]
            tenant = next((row for row in mine if row.level == LEVEL_TENANT), None)
            narrower = tuple(row for row in mine if row.level != LEVEL_TENANT)
            entries.append(SettingEntry(spec=spec, tenant=tenant, overrides=narrower))
        return tuple(entries)


@dataclass(frozen=True, slots=True)
class SaveOverrideCommand:
    """Set a value at the tenant level or for one site, item class, or item."""

    key: str
    level: str
    subject: str
    value: object
    expected_version: int | None = None


class SaveInsightsOverrideHandler(_Admin):
    """Create or replace one setting value."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: SaveOverrideCommand) -> StoredOverride:
        """Validate against the catalog and the tenant's data, then write at ``expected_version``."""
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE)
        self._refuse_expiry_when_compliance_off(tenant_id=tenant_id, key=command.key)
        try:
            validate_override_level(command.key, command.level)
            subject = validate_subject(command.level, command.subject)
            value = validate_value(command.key, command.value)
        except ValueError as exc:
            raise InsightsConfigInvalidError(str(exc)) from exc
        if command.level in (LEVEL_SITE, LEVEL_ITEM):
            dimension = DIMENSION_SITE if command.level == LEVEL_SITE else DIMENSION_ITEM
            if self._repo.missing_references(
                tenant_id=tenant_id, rules=(ScopeRule(dimension=dimension, value=subject),)
            ):
                raise InsightsConfigInvalidError(
                    f"No such {command.level} in this tenant", details={"subject": subject}
                )
        try:
            saved = self._repo.save_override(
                tenant_id=tenant_id,
                key=command.key,
                level=command.level,
                subject=subject,
                value=value,
                actor_id=user_id,
                expected_version=command.expected_version,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return saved


@dataclass(frozen=True, slots=True)
class RevokeOverrideCommand:
    """Remove one stored value so the next level up applies again."""

    override_id: UUID
    expected_version: int


class RevokeInsightsOverrideHandler(_Admin):
    """Revoke (never delete) one setting value."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: RevokeOverrideCommand) -> StoredOverride:
        """Revoke at ``expected_version``."""
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE)
        target = next(
            (row for row in self._repo.list_overrides(tenant_id=tenant_id) if row.id == command.override_id),
            None,
        )
        if target is not None:
            self._refuse_expiry_when_compliance_off(tenant_id=tenant_id, key=target.key)
        try:
            revoked = self._repo.revoke_override(
                tenant_id=tenant_id,
                override_id=command.override_id,
                actor_id=user_id,
                expected_version=command.expected_version,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return revoked


# ------------------------------------------------------------------------------ audit


class ListInsightsAuditHandler(_Admin):
    """Recent configuration.changed events for the admin audit view."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, limit: int = 50) -> tuple[AuditEntry, ...]:
        """Newest first. Configure or scope-assign can read the shared history."""
        grants = tuple(self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id))
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        if not (
            holds_permission(grants, INSIGHTS_CONFIGURE, stored=stored)
            or holds_permission(grants, INSIGHTS_SCOPE_ASSIGN, stored=stored)
        ):
            raise AuthorizationError(
                message=f"This needs the {INSIGHTS_CONFIGURE} or {INSIGHTS_SCOPE_ASSIGN} permission",
                details={"permission": INSIGHTS_CONFIGURE},
            )
        return self._repo.list_audit(tenant_id=tenant_id, limit=limit)


# ------------------------------------------------------------------------------ scope


class GetInsightsScopeHandler(_Admin):
    """A user's stored horizon."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, target_user_id: UUID) -> StoredScope:
        """The target's mode, version, and active rules."""
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_SCOPE_ASSIGN)
        if not self._repo.user_exists(tenant_id=tenant_id, user_id=target_user_id):
            raise InsightsConfigNotFoundError("No such user in this tenant")
        return self._repo.stored_scope(tenant_id=tenant_id, user_id=target_user_id)


@dataclass(frozen=True, slots=True)
class ReplaceScopeCommand:
    """Set a user's mode and the full set of rules that narrows it."""

    target_user_id: UUID
    mode: str
    rules: tuple[tuple[str, str], ...]
    expected_version: int


def _checked_rules(mode: str, rules: tuple[tuple[str, str], ...]) -> tuple[ScopeRule, ...]:
    """Validate raw ``(dimension, value)`` pairs, de-duplicate them, and check them against the mode."""
    if mode not in SCOPE_MODES:
        raise InsightsConfigInvalidError(f"mode must be one of {', '.join(sorted(SCOPE_MODES))}")
    unique: dict[tuple[str, str], ScopeRule] = {}
    for dimension, raw in rules:
        if dimension not in SCOPE_DIMENSIONS:
            raise InsightsConfigInvalidError(f"unknown rule dimension: {dimension}")
        value = raw.strip()
        if dimension == DIMENSION_ITEM_CLASS:
            if value not in ITEM_CLASSES:
                raise InsightsConfigInvalidError(f"unknown item class: {value or '(empty)'}")
        else:
            try:
                value = str(UUID(value))
            except ValueError as exc:
                raise InsightsConfigInvalidError(f"a {dimension} rule must be an id") from exc
        unique[(dimension, value)] = ScopeRule(dimension=dimension, value=value)
    if mode == SCOPE_MODE_RESTRICTED and not unique:
        raise InsightsConfigInvalidError("restricted needs at least one rule; use inherit_grants to remove limits")
    if mode != SCOPE_MODE_RESTRICTED and unique:
        raise InsightsConfigInvalidError("rules only apply in restricted mode")
    return tuple(unique.values())


class ReplaceInsightsScopeHandler(_Admin):
    """Replace a user's mode and rule set in one versioned step."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: ReplaceScopeCommand) -> StoredScope:
        """Validate the rules against the tenant's data, then write at ``expected_version``."""
        grants = self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_SCOPE_ASSIGN)
        if not self._repo.user_exists(tenant_id=tenant_id, user_id=command.target_user_id):
            raise InsightsConfigNotFoundError("No such user in this tenant")
        rules = _checked_rules(command.mode, command.rules)
        if command.mode == SCOPE_MODE_TENANT and not has_tenant_admin(grants):
            raise AuthorizationError(
                message="Only a tenant admin can give someone the whole tenant",
                details={"mode": SCOPE_MODE_TENANT},
            )
        missing = self._repo.missing_references(tenant_id=tenant_id, rules=rules)
        if missing:
            raise InsightsConfigInvalidError(
                "Some rules point at things that do not exist in this tenant",
                details={"missing": [{"dimension": rule.dimension, "value": rule.value} for rule in missing]},
            )
        try:
            saved = self._repo.replace_scope(
                tenant_id=tenant_id,
                user_id=command.target_user_id,
                mode=command.mode,
                rules=rules,
                actor_id=user_id,
                expected_version=command.expected_version,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return saved
