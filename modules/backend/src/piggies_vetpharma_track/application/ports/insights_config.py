"""Port: stored Insights configuration (per-user scope, scope rules, setting overrides)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.configuration import SettingOverride
from piggies_vetpharma_track.domain.insights import SCOPE_MODE_INHERIT_GRANTS, ScopeRule


@dataclass(frozen=True, slots=True)
class StoredUserScope:
    """How one user's horizon starts, and the active rules that narrow it."""

    mode: str = SCOPE_MODE_INHERIT_GRANTS
    rules: tuple[ScopeRule, ...] = ()


class InsightsConfigRepository(Protocol):
    """Read live configuration for the Insights reads. Rows are reloaded on every request."""

    def user_scope(self, *, tenant_id: UUID, user_id: UUID) -> StoredUserScope:
        """The user's mode and active rules. A user with no row inherits their grants."""

    def barn_sites(self, *, tenant_id: UUID, barn_ids: Collection[UUID]) -> dict[UUID, UUID]:
        """Map each known barn id to its site id. Unknown ids are left out, so they grant nothing."""

    def overrides(self, *, tenant_id: UUID) -> tuple[SettingOverride, ...]:
        """Active (not revoked) setting overrides."""

    def tenant_values(self, *, tenant_id: UUID) -> dict[str, object]:
        """Active tenant-wide values by setting key."""
