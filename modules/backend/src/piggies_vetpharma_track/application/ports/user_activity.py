"""Port: per-user activity timeline composed from existing operational facts.

No dedicated activity table. Events are projected at read time from membership,
grants, identities, and actor-linked operational rows. A future lakehouse export
(Parquet/Iceberg) can mirror the same event shape without changing the API.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol
from uuid import UUID

ACTIVITY_KINDS: Final[frozenset[str]] = frozenset(
    {
        "membership_created",
        "membership_deactivated",
        "role_granted",
        "identity_linked",
        "ledger_movement",
        "transfer_recorded",
        "count_opened",
        "count_closed",
        "replenishment_decided",
        "replenishment_dispatched",
        "vfd_issued",
        "access_request_decided",
    },
)

# UI category → kinds (API still accepts exact kinds).
ACTIVITY_CATEGORIES: Final[dict[str, frozenset[str]]] = {
    "access": frozenset(
        {
            "membership_created",
            "membership_deactivated",
            "role_granted",
            "identity_linked",
            "access_request_decided",
        },
    ),
    "ops": frozenset(
        {
            "ledger_movement",
            "transfer_recorded",
            "count_opened",
            "count_closed",
            "replenishment_decided",
            "replenishment_dispatched",
        },
    ),
    "compliance": frozenset({"vfd_issued"}),
}


@dataclass(frozen=True, slots=True)
class UserActivityEvent:
    """One timeline entry for the admin activity view."""

    occurred_at: datetime
    kind: str
    ref_type: str | None
    ref_id: UUID | None
    details: dict[str, str]


@dataclass(frozen=True, slots=True)
class UserActivityQuery:
    """Read filters for the composed timeline."""

    limit: int = 50
    kinds: frozenset[str] | None = None
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class UserActivityPage:
    """Result of a filtered activity query."""

    user_found: bool
    events: tuple[UserActivityEvent, ...]


class UserActivityRepository(Protocol):
    """Compose activity for one tenant user from live OLTP sources."""

    def list_for_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        query: UserActivityQuery,
    ) -> UserActivityPage:
        """Return newest-first events. ``user_found`` is False when the user row is missing."""
        ...
