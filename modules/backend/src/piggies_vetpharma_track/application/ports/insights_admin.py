"""Port: writes to the stored Insights configuration (setting overrides and per-user scope)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.insights import ScopeRule


@dataclass(frozen=True, slots=True)
class StoredOverride:
    """An active setting value at one level. ``version`` is bumped on every change."""

    id: UUID
    key: str
    level: str
    subject: str
    value: object
    version: int
    created_at: datetime | None


@dataclass(frozen=True, slots=True)
class StoredRule:
    """An active scope rule."""

    id: UUID
    rule: ScopeRule


@dataclass(frozen=True, slots=True)
class StoredScope:
    """A user's stored Insights horizon. ``version`` 0 means nothing is stored yet."""

    user_id: UUID
    mode: str
    version: int
    rules: tuple[StoredRule, ...]


@dataclass(frozen=True, slots=True)
class AuditEntry:  # pylint: disable=too-many-instance-attributes
    """One ``configuration.changed`` outbox row for the admin audit view."""

    id: UUID
    created_at: datetime
    aggregate_type: str
    aggregate_id: UUID
    actor_user_id: str | None
    action: str | None
    setting_key: str | None
    before: object
    after: object
    payload: dict[str, object]


class InsightsAdminRepository(Protocol):
    """Read and write Insights configuration under the request's tenant context."""

    def list_overrides(self, *, tenant_id: UUID) -> tuple[StoredOverride, ...]:
        """Every active override, tenant-level values included."""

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
        """Create the value (``expected_version`` None) or replace it at that version.

        Raises ``StaleInsightsConfigError`` when the stored version differs.
        """

    def revoke_override(
        self, *, tenant_id: UUID, override_id: UUID, actor_id: UUID, expected_version: int
    ) -> StoredOverride:
        """Revoke an active override at ``expected_version``. Raises not-found or stale."""

    def user_exists(self, *, tenant_id: UUID, user_id: UUID) -> bool:
        """Whether the user belongs to the tenant."""

    def stored_scope(self, *, tenant_id: UUID, user_id: UUID) -> StoredScope:
        """The user's mode, version, and active rules (version 0 when nothing is stored)."""

    def missing_references(self, *, tenant_id: UUID, rules: tuple[ScopeRule, ...]) -> tuple[ScopeRule, ...]:
        """The id-based rules whose entity does not exist in the tenant."""

    def replace_scope(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        mode: str,
        rules: tuple[ScopeRule, ...],
        actor_id: UUID,
        expected_version: int,
    ) -> StoredScope:
        """Set the mode and make ``rules`` the active rule set. Raises stale on a version mismatch."""

    def list_audit(self, *, tenant_id: UUID, limit: int = 50) -> tuple[AuditEntry, ...]:
        """Recent configuration.changed events, newest first."""
