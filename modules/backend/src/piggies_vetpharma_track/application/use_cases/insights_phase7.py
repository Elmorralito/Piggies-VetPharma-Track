"""Phase 7 commands: shared saved views, FX policy, and configuration templates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from piggies_vetpharma_track.application.ports.insights_admin import InsightsAdminRepository, StoredOverride
from piggies_vetpharma_track.application.ports.insights_phase7 import (
    InsightsPhase7Repository,
    StoredFxPolicy,
    StoredFxRate,
    StoredSavedView,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.catalog import ITEM_CLASSES
from piggies_vetpharma_track.domain.configuration import (
    LEVEL_ITEM,
    LEVEL_ITEM_CLASS,
    LEVEL_SITE,
    LEVEL_TENANT,
    validate_override_level,
    validate_subject,
    validate_value,
)
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import INSIGHTS_CONFIGURE, INSIGHTS_VIEW
from piggies_vetpharma_track.domain.insights import (
    DIMENSION_ITEM,
    DIMENSION_SITE,
    InsightsConfigInvalidError,
    ScopeRule,
    holds_permission,
)
from piggies_vetpharma_track.reference import require_currency

SAVED_ROUTES = frozenset(
    {
        "/insights",
        "/insights/purchasing",
        "/insights/monthly",
        "/insights/stock",
        "/insights/waste",
        "/insights/expiry",
        "/insights/balance",
    }
)
SAVED_PARAM_KEYS = frozenset(
    {
        "site_id",
        "barn_id",
        "stage_id",
        "item_class",
        "item_id",
        "reference_product_id",
        "supplier_id",
        "group_by",
        "from",
        "to",
        "bucket",
        "currency",
        "cover_min_days",
        "cover_max_days",
        "cover_basis",
    }
)


def _clean_params(params: dict[str, Any]) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for key, value in params.items():
        if key not in SAVED_PARAM_KEYS:
            raise InsightsConfigInvalidError(f"Unknown filter: {key}", details={"key": str(key)})
        text = str(value).strip()
        if not text or len(text) > 80:
            raise InsightsConfigInvalidError(f"Invalid filter value: {key}")
        cleaned[key] = text
    if len(cleaned) > 40:
        raise InsightsConfigInvalidError("A saved view has too many filters")
    return cleaned


def _clean_route(route: str) -> str:
    text = route.strip()
    if text not in SAVED_ROUTES:
        raise InsightsConfigInvalidError("A saved view must point at an Insights page", details={"route": text})
    return text


class _Phase7:
    def __init__(
        self,
        *,
        repo: InsightsPhase7Repository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._grants = grants
        self._uow = uow

    def _require(self, *, tenant_id: UUID, user_id: UUID, permission: str) -> None:
        grants = tuple(self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id))
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        if not holds_permission(grants, permission, stored=stored):
            raise AuthorizationError(
                message=f"This needs the {permission} permission", details={"permission": permission}
            )

    def _can(self, *, tenant_id: UUID, user_id: UUID, permission: str) -> bool:
        grants = tuple(self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id))
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        return holds_permission(grants, permission, stored=stored)


@dataclass(frozen=True, slots=True)
class SaveViewCommand:
    """Create or replace the caller's view of this name."""

    name: str
    route: str
    params: dict[str, Any]
    shared_with_tenant: bool = False
    is_default: bool = False


class ListSavedViewsHandler(_Phase7):
    """Views the caller owns and views shared with the tenant."""

    def handle(self, *, tenant_id: UUID, user_id: UUID) -> tuple[StoredSavedView, ...]:
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_VIEW)
        return self._repo.list_views(tenant_id=tenant_id, user_id=user_id)


class SaveSavedViewHandler(_Phase7):
    """Save the current filters. Sharing with the tenant needs ``insights.configure``."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: SaveViewCommand) -> StoredSavedView:
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_VIEW)
        if command.shared_with_tenant and not self._can(
            tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE
        ):
            raise AuthorizationError(
                message="Sharing a view needs the insights.configure permission",
                details={"permission": INSIGHTS_CONFIGURE},
            )
        name = command.name.strip()
        if not name or len(name) > 120:
            raise InsightsConfigInvalidError("A saved view needs a name")
        try:
            saved = self._repo.save_view(
                tenant_id=tenant_id,
                owner_user_id=user_id,
                name=name,
                route=_clean_route(command.route),
                params=_clean_params(command.params),
                is_default=command.is_default,
                shared_with_tenant=command.shared_with_tenant,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return saved


@dataclass(frozen=True, slots=True)
class UpdateViewCommand:
    """Replace one view the caller owns."""

    view_id: UUID
    name: str
    route: str
    params: dict[str, Any]
    expected_version: int
    shared_with_tenant: bool = False
    is_default: bool = False


class UpdateSavedViewHandler(_Phase7):
    """Replace a view. Only the owner may change it."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, command: UpdateViewCommand) -> StoredSavedView:
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_VIEW)
        if command.shared_with_tenant and not self._can(
            tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE
        ):
            raise AuthorizationError(
                message="Sharing a view needs the insights.configure permission",
                details={"permission": INSIGHTS_CONFIGURE},
            )
        name = command.name.strip()
        if not name or len(name) > 120:
            raise InsightsConfigInvalidError("A saved view needs a name")
        try:
            saved = self._repo.update_view(
                tenant_id=tenant_id,
                view_id=command.view_id,
                owner_user_id=user_id,
                name=name,
                route=_clean_route(command.route),
                params=_clean_params(command.params),
                is_default=command.is_default,
                shared_with_tenant=command.shared_with_tenant,
                expected_version=command.expected_version,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return saved


class DeleteSavedViewHandler(_Phase7):
    """Remove a view the caller owns."""

    def handle(self, *, tenant_id: UUID, user_id: UUID, view_id: UUID, expected_version: int) -> None:
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_VIEW)
        try:
            self._repo.delete_view(
                tenant_id=tenant_id,
                view_id=view_id,
                owner_user_id=user_id,
                expected_version=expected_version,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise


class FxPolicyHandler(_Phase7):
    """Read and set the reporting currency, and append quotes."""

    def read(self, *, tenant_id: UUID, user_id: UUID) -> tuple[StoredFxPolicy, tuple[StoredFxRate, ...]]:
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE)
        return self._repo.get_policy(tenant_id=tenant_id), self._repo.list_rates(tenant_id=tenant_id)

    def quotes_for_read(self, *, tenant_id: UUID) -> tuple[StoredFxPolicy, tuple[StoredFxRate, ...]]:
        """Policy and quotes for an Insights read. No extra permission beyond the read itself."""
        policy = self._repo.get_policy(tenant_id=tenant_id)
        if policy.reporting_currency is None:
            return policy, ()
        return policy, self._repo.list_rates(tenant_id=tenant_id, to_currency=policy.reporting_currency)

    def save_policy(
        self, *, tenant_id: UUID, user_id: UUID, reporting_currency: str | None, expected_version: int
    ) -> StoredFxPolicy:
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE)
        currency = (
            None
            if reporting_currency is None or not reporting_currency.strip()
            else require_currency(reporting_currency)
        )
        try:
            saved = self._repo.save_policy(
                tenant_id=tenant_id,
                reporting_currency=currency,
                actor_id=user_id,
                expected_version=expected_version,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return saved

    def append_rate(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        from_currency: str,
        to_currency: str,
        rate: Decimal,
        effective_on: date,
    ) -> StoredFxRate:
        self._require(tenant_id=tenant_id, user_id=user_id, permission=INSIGHTS_CONFIGURE)
        source = require_currency(from_currency)
        target = require_currency(to_currency)
        if source == target:
            raise InsightsConfigInvalidError("An exchange rate needs two different currencies")
        if rate <= 0:
            raise InsightsConfigInvalidError("An exchange rate must be greater than zero")
        try:
            saved = self._repo.append_rate(
                tenant_id=tenant_id,
                from_currency=source,
                to_currency=target,
                rate=rate,
                effective_on=effective_on,
                actor_id=user_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return saved


@dataclass(frozen=True, slots=True)
class TemplateOverride:
    """One row of a configuration template."""

    key: str
    level: str
    subject: str
    value: object
    expected_version: int | None = None


@dataclass(frozen=True, slots=True)
class ConfigurationTemplate:
    """The JSON file an administrator exports and imports."""

    tenant_id: UUID | None
    overrides: tuple[StoredOverride, ...]


class ExportConfigurationHandler:
    """A JSON snapshot of stored Insights overrides. Defaults that were never saved are left out."""

    def __init__(self, *, admin: InsightsAdminRepository, grants: SiteRoleGrantRepository) -> None:
        self._admin = admin
        self._grants = grants

    def handle(self, *, tenant_id: UUID, user_id: UUID) -> ConfigurationTemplate:
        grants = tuple(self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id))
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        if not holds_permission(grants, INSIGHTS_CONFIGURE, stored=stored):
            raise AuthorizationError(
                message="This needs the insights.configure permission",
                details={"permission": INSIGHTS_CONFIGURE},
            )
        return ConfigurationTemplate(tenant_id=tenant_id, overrides=self._admin.list_overrides(tenant_id=tenant_id))


class ImportConfigurationHandler:
    """Apply a template inside the caller's tenant. A foreign tenant id is rejected.

    When the file names this tenant, each row is version-checked. When ``tenant_id`` is
    omitted, missing rows are created and existing rows still require ``expected_version``.
    A site or item id that does not exist here fails the whole import before anything is written.
    """

    def __init__(
        self,
        *,
        admin: InsightsAdminRepository,
        grants: SiteRoleGrantRepository,
        uow: UnitOfWork,
    ) -> None:
        self._admin = admin
        self._grants = grants
        self._uow = uow

    def handle(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        file_tenant_id: UUID | None,
        overrides: tuple[TemplateOverride, ...],
    ) -> int:
        grants = tuple(self._grants.list_for_user(tenant_id=tenant_id, user_id=user_id))
        stored = self._grants.stored_permissions(tenant_id=tenant_id)
        if not holds_permission(grants, INSIGHTS_CONFIGURE, stored=stored):
            raise AuthorizationError(
                message="This needs the insights.configure permission",
                details={"permission": INSIGHTS_CONFIGURE},
            )
        if file_tenant_id is not None and file_tenant_id != tenant_id:
            raise InsightsConfigInvalidError(
                "This file belongs to another organization",
                details={"tenant_id": str(file_tenant_id)},
            )
        prepared: list[tuple[TemplateOverride, str, object, int | None]] = []
        seen: set[tuple[str, str, str]] = set()
        for row in overrides:
            try:
                validate_override_level(row.key, row.level)
                subject = validate_subject(row.level, row.subject)
                value = validate_value(row.key, row.value)
            except ValueError as exc:
                raise InsightsConfigInvalidError(str(exc), details={"key": row.key}) from exc
            if row.level == LEVEL_ITEM_CLASS and subject not in ITEM_CLASSES:
                raise InsightsConfigInvalidError(f"Unknown item class: {subject}", details={"key": row.key})
            identity = (row.key, row.level, subject)
            if identity in seen:
                raise InsightsConfigInvalidError(
                    "This file repeats a setting",
                    details={"key": row.key, "level": row.level, "subject": subject},
                )
            seen.add(identity)
            if row.level in (LEVEL_SITE, LEVEL_ITEM):
                dimension = DIMENSION_SITE if row.level == LEVEL_SITE else DIMENSION_ITEM
                if self._admin.missing_references(
                    tenant_id=tenant_id, rules=(ScopeRule(dimension=dimension, value=subject),)
                ):
                    raise InsightsConfigInvalidError(
                        f"No such {row.level} in this organization",
                        details={"key": row.key, "subject": subject},
                    )
            version = row.expected_version
            if file_tenant_id is None:
                existing = self._active(tenant_id, row.key, row.level, subject)
                version = None if existing is None else row.expected_version
                if existing is not None and version is None:
                    raise InsightsConfigInvalidError(
                        "This organization already has this value; include expected_version",
                        details={"key": row.key, "current_version": existing.version},
                    )
            prepared.append((row, subject, value, version))
        try:
            for row, subject, value, version in prepared:
                self._admin.save_override(
                    tenant_id=tenant_id,
                    key=row.key,
                    level=row.level,
                    subject=subject,
                    value=value,
                    actor_id=user_id,
                    expected_version=version,
                )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return len(prepared)

    def _active(self, tenant_id: UUID, key: str, level: str, subject: str) -> StoredOverride | None:
        if level == LEVEL_TENANT:
            subject = subject or "tenant"
        for row in self._admin.list_overrides(tenant_id=tenant_id):
            if row.key == key and row.level == level and row.subject == subject:
                return row
        return None
