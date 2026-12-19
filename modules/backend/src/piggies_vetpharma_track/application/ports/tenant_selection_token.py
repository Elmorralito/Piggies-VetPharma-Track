"""Port for the short-lived ticket that lets a person choose a linked tenant."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

# Proof kinds on the choice ticket. Password and OAuth tickets are not interchangeable.
PROOF_PASSWORD = "password"  # papita: allow-secret -- ticket proof label, not a credential
PROOF_OAUTH = "oauth"


@dataclass(frozen=True, slots=True)
class TenantChoice:
    """A tenant the person may enter with the account that was just proved."""

    slug: str
    name: str
    user_id: UUID


@dataclass(frozen=True, slots=True)
class TenantSelection:
    """Verified contents of a tenant-choice ticket. Not a session."""

    proof: str
    email: str
    provider: str
    issuer: str
    subject: str
    tenants: tuple[TenantChoice, ...]
    profile_name: str | None = None


class TenantSelectionTokenService(Protocol):
    """Sign and read a ticket that cannot be used as a session."""

    def issue(
        self,
        *,
        proof: str,
        email: str,
        tenants: tuple[TenantChoice, ...],
        provider: str = "",
        issuer: str = "",
        subject: str = "",
        profile_name: str | None = None,
    ) -> str:
        """Return a short-lived ticket naming the tenants this proof may enter."""

    def read(self, token: str) -> TenantSelection:
        """Return the ticket contents, or raise when it is not a live choice ticket."""
