"""SQLAlchemy adapter that writes Insights configuration (setting overrides and per-user scope)."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.insights_admin import (
    AuditEntry,
    StoredOverride,
    StoredRule,
    StoredScope,
)
from piggies_vetpharma_track.domain.insights import (
    DIMENSION_BARN,
    DIMENSION_ITEM,
    DIMENSION_PRODUCTION_STAGE,
    DIMENSION_REFERENCE_PRODUCT,
    DIMENSION_SITE,
    DIMENSION_SUPPLIER,
    SCOPE_MODE_INHERIT_GRANTS,
    InsightsConfigNotFoundError,
    ScopeRule,
    StaleInsightsConfigError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    InventoryItem,
    ProductionStage,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
from piggies_vetpharma_track.infrastructure.persistence.models.insights import (
    ConfigurationOverride,
    InsightsScopeRule,
    InsightsUserScope,
)
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import Supplier
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import OutboxEvent
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox

CONFIGURATION_CHANGED = "configuration.changed"
_AUDIT_AGGREGATES = frozenset({"configuration_override", "insights_user_scope"})

_REFERENCED: dict[str, Any] = {
    DIMENSION_SITE: Site,
    DIMENSION_BARN: Barn,
    DIMENSION_ITEM: InventoryItem,
    DIMENSION_REFERENCE_PRODUCT: ReferenceProduct,
    DIMENSION_SUPPLIER: Supplier,
    DIMENSION_PRODUCTION_STAGE: ProductionStage,
}


def _to_json(value: object) -> object:
    """JSONB cannot hold a Decimal or a tuple. The catalog reads both back from text and lists."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [_to_json(entry) for entry in value]
    return value


def _stored(row: ConfigurationOverride) -> StoredOverride:
    return StoredOverride(
        id=row.id,
        key=row.setting_key,
        level=row.scope_kind,
        subject=row.scope_value,
        value=row.value,
        version=row.version,
        created_at=row.created_at,
    )


def _scope_snapshot(scope: StoredScope) -> dict[str, Any]:
    return {
        "mode": scope.mode,
        "version": scope.version,
        "rules": [{"dimension": entry.rule.dimension, "value": entry.rule.value} for entry in scope.rules],
    }


class SqlAlchemyInsightsAdminRepository:
    """Versioned writes. Rows are revoked rather than edited away, so history survives.

    Every write emits ``configuration.changed`` with the before and after values and the actor.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def _audit(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        aggregate_type: str,
        aggregate_id: UUID,
        actor_id: UUID,
        change: dict[str, Any],
    ) -> None:
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type=CONFIGURATION_CHANGED,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload={"actor_user_id": str(actor_id), **change},
        )

    def _audit_override(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        row: ConfigurationOverride,
        actor_id: UUID,
        action: str,
        before: object,
        after: object,
    ) -> None:
        self._audit(
            tenant_id=tenant_id,
            aggregate_type="configuration_override",
            aggregate_id=row.id,
            actor_id=actor_id,
            change={
                "action": action,
                "setting_key": row.setting_key,
                "level": row.scope_kind,
                "subject": row.scope_value,
                "version": row.version,
                "before": before,
                "after": after,
            },
        )

    # ----------------------------------------------------------------- overrides

    def list_overrides(self, *, tenant_id: UUID) -> tuple[StoredOverride, ...]:
        """Every active override, tenant-level values included."""
        rows = self._session.scalars(
            select(ConfigurationOverride)
            .where(ConfigurationOverride.tenant_id == tenant_id, ConfigurationOverride.revoked_at.is_(None))
            .order_by(
                ConfigurationOverride.setting_key,
                ConfigurationOverride.scope_kind,
                ConfigurationOverride.scope_value,
            )
        ).all()
        return tuple(_stored(row) for row in rows)

    def _active_override(self, *, tenant_id: UUID, key: str, level: str, subject: str) -> ConfigurationOverride | None:
        return self._session.scalars(
            select(ConfigurationOverride)
            .where(
                ConfigurationOverride.tenant_id == tenant_id,
                ConfigurationOverride.setting_key == key,
                ConfigurationOverride.scope_kind == level,
                ConfigurationOverride.scope_value == subject,
                ConfigurationOverride.revoked_at.is_(None),
            )
            .with_for_update()
        ).one_or_none()

    def save_override(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        key: str,
        level: str,
        subject: str,
        value: object,
        actor_id: UUID,
        expected_version: int | None,
    ) -> StoredOverride:
        """Create the value (``expected_version`` None) or replace it at that version."""
        row = self._active_override(tenant_id=tenant_id, key=key, level=level, subject=subject)
        if row is None:
            if expected_version is not None:
                raise StaleInsightsConfigError("This value was removed; reload before changing it")
            row = ConfigurationOverride(
                tenant_id=tenant_id,
                setting_key=key,
                scope_kind=level,
                scope_value=subject,
                value=_to_json(value),
                version=1,
                created_by_user_id=actor_id,
            )
            try:
                with self._session.begin_nested():
                    self._session.add(row)
            except IntegrityError as exc:  # another writer created the same value first
                raise StaleInsightsConfigError("This value was just set by someone else; reload") from exc
            self._session.refresh(row)
            self._audit_override(
                tenant_id=tenant_id, row=row, actor_id=actor_id, action="created", before=None, after=row.value
            )
            return _stored(row)
        if expected_version != row.version:
            raise StaleInsightsConfigError(
                "This value changed since you loaded it; reload before changing it",
                details={"current_version": row.version},
            )
        before = row.value
        row.value = _to_json(value)
        row.version = row.version + 1
        self._session.flush()
        self._audit_override(
            tenant_id=tenant_id, row=row, actor_id=actor_id, action="updated", before=before, after=row.value
        )
        return _stored(row)

    def revoke_override(
        self, *, tenant_id: UUID, override_id: UUID, actor_id: UUID, expected_version: int
    ) -> StoredOverride:
        """Revoke an active override at ``expected_version``."""
        row = self._session.scalars(
            select(ConfigurationOverride)
            .where(
                ConfigurationOverride.tenant_id == tenant_id,
                ConfigurationOverride.id == override_id,
                ConfigurationOverride.revoked_at.is_(None),
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            raise InsightsConfigNotFoundError("No such active setting value")
        if row.version != expected_version:
            raise StaleInsightsConfigError(
                "This value changed since you loaded it; reload before removing it",
                details={"current_version": row.version},
            )
        stored = _stored(row)
        row.revoked_at = datetime.now(tz=UTC)
        row.revoked_by_user_id = actor_id
        self._session.flush()
        self._audit_override(
            tenant_id=tenant_id, row=row, actor_id=actor_id, action="revoked", before=row.value, after=None
        )
        return stored

    # --------------------------------------------------------------------- scope

    def user_exists(self, *, tenant_id: UUID, user_id: UUID) -> bool:
        """Whether the user belongs to the tenant."""
        return (
            self._session.scalar(select(AppUser.id).where(AppUser.tenant_id == tenant_id, AppUser.id == user_id))
            is not None
        )

    def _active_rules(self, *, tenant_id: UUID, user_id: UUID) -> list[InsightsScopeRule]:
        return list(
            self._session.scalars(
                select(InsightsScopeRule)
                .where(
                    InsightsScopeRule.tenant_id == tenant_id,
                    InsightsScopeRule.user_id == user_id,
                    InsightsScopeRule.revoked_at.is_(None),
                )
                .order_by(InsightsScopeRule.dimension, InsightsScopeRule.value)
            ).all()
        )

    def stored_scope(self, *, tenant_id: UUID, user_id: UUID) -> StoredScope:
        """The user's mode, version, and active rules (version 0 when nothing is stored)."""
        scope = self._session.get(InsightsUserScope, (tenant_id, user_id))
        rules = tuple(
            StoredRule(id=row.id, rule=ScopeRule(dimension=row.dimension, value=row.value))
            for row in self._active_rules(tenant_id=tenant_id, user_id=user_id)
        )
        if scope is None:
            return StoredScope(user_id=user_id, mode=SCOPE_MODE_INHERIT_GRANTS, version=0, rules=rules)
        return StoredScope(user_id=user_id, mode=scope.mode, version=scope.version, rules=rules)

    def missing_references(self, *, tenant_id: UUID, rules: tuple[ScopeRule, ...]) -> tuple[ScopeRule, ...]:
        """The id-based rules whose entity does not exist in the tenant."""
        wanted: dict[str, set[UUID]] = defaultdict(set)
        for rule in rules:
            if rule.dimension in _REFERENCED:
                wanted[rule.dimension].add(UUID(rule.value))
        found: dict[str, set[UUID]] = {}
        for dimension, ids in wanted.items():
            model = _REFERENCED[dimension]
            found[dimension] = set(
                self._session.scalars(select(model.id).where(model.tenant_id == tenant_id, model.id.in_(ids))).all()
            )
        return tuple(
            rule
            for rule in rules
            if rule.dimension in _REFERENCED and UUID(rule.value) not in found.get(rule.dimension, set())
        )

    def replace_scope(  # pylint: disable=too-many-arguments,too-many-locals
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        mode: str,
        rules: tuple[ScopeRule, ...],
        actor_id: UUID,
        expected_version: int,
    ) -> StoredScope:
        """Set the mode and make ``rules`` the active rule set."""
        scope = self._session.scalars(
            select(InsightsUserScope)
            .where(InsightsUserScope.tenant_id == tenant_id, InsightsUserScope.user_id == user_id)
            .with_for_update()
        ).one_or_none()
        before = self.stored_scope(tenant_id=tenant_id, user_id=user_id)
        if scope is None:
            if expected_version != 0:
                raise StaleInsightsConfigError("This scope was reset; reload before changing it")
            scope = InsightsUserScope(
                tenant_id=tenant_id, user_id=user_id, mode=mode, version=1, updated_by_user_id=actor_id
            )
            try:
                with self._session.begin_nested():
                    self._session.add(scope)
            except IntegrityError as exc:
                raise StaleInsightsConfigError("This scope was just set by someone else; reload") from exc
        else:
            if scope.version != expected_version:
                raise StaleInsightsConfigError(
                    "This scope changed since you loaded it; reload before changing it",
                    details={"current_version": scope.version},
                )
            scope.mode = mode
            scope.version = scope.version + 1
            scope.updated_by_user_id = actor_id
            scope.updated_at = datetime.now(tz=UTC)
        desired = {(rule.dimension, rule.value) for rule in rules}
        active = self._active_rules(tenant_id=tenant_id, user_id=user_id)
        for row in active:
            if (row.dimension, row.value) not in desired:
                row.revoked_at = datetime.now(tz=UTC)
                row.revoked_by_user_id = actor_id
        have = {(row.dimension, row.value) for row in active}
        self._session.flush()  # revoke first so the unique active-rule index never sees a duplicate
        for dimension, value in sorted(desired - have):
            self._session.add(
                InsightsScopeRule(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    dimension=dimension,
                    value=value,
                    created_by_user_id=actor_id,
                )
            )
        self._session.flush()
        self._session.refresh(scope)
        after = self.stored_scope(tenant_id=tenant_id, user_id=user_id)
        self._audit(
            tenant_id=tenant_id,
            aggregate_type="insights_user_scope",
            aggregate_id=user_id,
            actor_id=actor_id,
            change={"action": "replaced", "before": _scope_snapshot(before), "after": _scope_snapshot(after)},
        )
        return after

    def list_audit(self, *, tenant_id: UUID, limit: int = 50) -> tuple[AuditEntry, ...]:
        """Recent configuration.changed events for settings, overrides, and scope."""
        rows = self._session.scalars(
            select(OutboxEvent)
            .where(
                OutboxEvent.tenant_id == tenant_id,
                OutboxEvent.event_type == CONFIGURATION_CHANGED,
                OutboxEvent.aggregate_type.in_(_AUDIT_AGGREGATES),
            )
            .order_by(OutboxEvent.created_at.desc(), OutboxEvent.id.desc())
            .limit(limit)
        ).all()
        entries: list[AuditEntry] = []
        for row in rows:
            payload = dict(row.payload or {})
            entries.append(
                AuditEntry(
                    id=row.id,
                    created_at=row.created_at,
                    aggregate_type=row.aggregate_type,
                    aggregate_id=row.aggregate_id,
                    actor_user_id=str(payload.get("actor_user_id") or "") or None,
                    action=str(payload["action"]) if payload.get("action") is not None else None,
                    setting_key=str(payload["setting_key"]) if payload.get("setting_key") is not None else None,
                    before=payload.get("before"),
                    after=payload.get("after"),
                    payload=payload,
                )
            )
        return tuple(entries)
