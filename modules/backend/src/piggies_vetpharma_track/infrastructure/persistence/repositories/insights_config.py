"""SQLAlchemy adapter for stored Insights configuration."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.insights_config import StoredUserScope
from piggies_vetpharma_track.domain.configuration import SettingOverride
from piggies_vetpharma_track.domain.insights import ScopeRule
from piggies_vetpharma_track.infrastructure.persistence.models.insights import (
    ConfigurationOverride,
    InsightsScopeRule,
    InsightsUserScope,
)
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn


class SqlAlchemyInsightsConfigRepository:
    """Read user scope, scope rules, and overrides under the request's tenant context."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def user_scope(self, *, tenant_id: UUID, user_id: UUID) -> StoredUserScope:
        """The user's mode and active rules. A user with no row inherits their grants."""
        stored = self._session.execute(
            select(InsightsUserScope.mode).where(
                InsightsUserScope.tenant_id == tenant_id,
                InsightsUserScope.user_id == user_id,
            )
        ).scalar_one_or_none()
        rules = self._session.execute(
            select(InsightsScopeRule.dimension, InsightsScopeRule.value).where(
                InsightsScopeRule.tenant_id == tenant_id,
                InsightsScopeRule.user_id == user_id,
                InsightsScopeRule.revoked_at.is_(None),
            )
        ).all()
        active = tuple(ScopeRule(dimension=row.dimension, value=row.value) for row in rules)
        return StoredUserScope(rules=active) if stored is None else StoredUserScope(mode=stored, rules=active)

    def barn_sites(self, *, tenant_id: UUID, barn_ids: Collection[UUID]) -> dict[UUID, UUID]:
        """Map each known barn id to its site id. Unknown ids are left out, so they grant nothing."""
        if not barn_ids:
            return {}
        rows = self._session.execute(
            select(Barn.id, Barn.site_id).where(Barn.tenant_id == tenant_id, Barn.id.in_(tuple(barn_ids)))
        ).all()
        return {row.id: row.site_id for row in rows}

    def overrides(self, *, tenant_id: UUID) -> tuple[SettingOverride, ...]:
        """Active (not revoked) setting overrides."""
        rows = self._session.execute(
            select(
                ConfigurationOverride.setting_key,
                ConfigurationOverride.scope_kind,
                ConfigurationOverride.scope_value,
                ConfigurationOverride.value,
            ).where(ConfigurationOverride.tenant_id == tenant_id, ConfigurationOverride.revoked_at.is_(None))
        ).all()
        found: list[SettingOverride] = []
        for row in rows:
            try:
                found.append(
                    SettingOverride(key=row.setting_key, level=row.scope_kind, subject=row.scope_value, value=row.value)
                )
            except ValueError:
                continue  # a level the resolver does not know can never apply
        return tuple(found)

    def tenant_values(self, *, tenant_id: UUID) -> dict[str, object]:
        """Active tenant-wide values by setting key."""
        rows = self._session.execute(
            select(ConfigurationOverride.setting_key, ConfigurationOverride.value).where(
                ConfigurationOverride.tenant_id == tenant_id,
                ConfigurationOverride.scope_kind == "tenant",
                ConfigurationOverride.revoked_at.is_(None),
            )
        ).all()
        return {row.setting_key: row.value for row in rows}
