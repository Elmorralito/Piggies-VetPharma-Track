"""Port for tenant-scoped external identity bindings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.user_auth_repository import AuthenticatedUserRecord


class ExternalIdentityConflictError(Exception):
    """The user already has a different subject for this provider, or the subject is taken."""


@dataclass(frozen=True, slots=True)
class BoundExternalAccount:
    """One tenant a provider subject is already linked to, and the user in it."""

    user: AuthenticatedUserRecord
    tenant_slug: str
    tenant_name: str


@dataclass(frozen=True, slots=True)
class EmailAccount:
    """A pre-created user whose email matches a verified provider email."""

    user: AuthenticatedUserRecord
    tenant_slug: str
    tenant_name: str
    provider_subject: str | None


@dataclass(frozen=True, slots=True)
class NewExternalIdentity:
    """Binding to persist. Does not change the user's password."""

    tenant_id: UUID
    user_id: UUID
    provider: str
    issuer: str
    subject: str
    email_at_link: str


class ExternalIdentityRepository(Protocol):
    """Load users and persist provider subjects inside one tenant."""

    def find_by_tenant_slug_and_email(
        self,
        *,
        tenant_slug: str,
        email: str,
    ) -> AuthenticatedUserRecord | None:
        """Return the user when the slug and email match; else None."""

    def list_bound_accounts(
        self,
        *,
        provider: str,
        issuer: str,
        subject: str,
    ) -> tuple[BoundExternalAccount, ...]:
        """Return every tenant this provider account is already linked to."""

    def list_email_accounts(self, *, email: str, provider: str) -> tuple[EmailAccount, ...]:
        """Return every tenant user with this email, plus that provider's subject if any."""

    def user_provider_subject(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        provider: str,
    ) -> str | None:
        """Return the subject already bound to this user and provider, if any."""

    def list_providers_for_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> frozenset[str]:
        """Return every provider code linked to this user in the tenant."""

    def link(self, identity: NewExternalIdentity) -> None:
        """Insert the binding. Raise ExternalIdentityConflictError on a unique collision."""
