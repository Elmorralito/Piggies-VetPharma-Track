"""Port: live membership + idle policy for JWT resolve (defense in depth)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class MembershipGate:
    """Active flag plus current tenant idle policy (minutes)."""

    is_active: bool
    session_idle_timeout_minutes: int


class MembershipStatusReader(Protocol):
    """Load whether a JWT subject is still an active tenant membership."""

    def load(self, *, tenant_id: UUID, user_id: UUID) -> MembershipGate | None:
        """Return gate for the membership, or None when the user row is missing."""
