"""Persistence port for personal API access tokens."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ApiAccessTokenRecord:  # pylint: disable=too-many-instance-attributes
    """Stored token. ``token_hash`` is the only credential; the secret is never stored."""

    id: UUID
    tenant_id: UUID
    user_id: UUID
    name: str
    token_prefix: str
    token_hash: str
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    revoked_by_user_id: UUID | None
    owner_email: str
    owner_display_name: str


@dataclass(frozen=True, slots=True)
class NewApiAccessToken:  # pylint: disable=too-many-instance-attributes
    """Values for an insert. The hash is already computed."""

    id: UUID
    tenant_id: UUID
    user_id: UUID
    name: str
    token_prefix: str
    token_hash: str
    created_at: datetime
    expires_at: datetime


class ApiAccessTokenRepository(Protocol):
    """Tenant-scoped token storage. ``find_by_hash`` runs before row-level security is set."""

    def list_for_user(self, *, tenant_id: UUID, user_id: UUID) -> tuple[ApiAccessTokenRecord, ...]:
        """Tokens owned by one user, newest first."""

    def list_for_tenant(self, *, tenant_id: UUID) -> tuple[ApiAccessTokenRecord, ...]:
        """Every token in the tenant, newest first."""

    def get(self, *, tenant_id: UUID, token_id: UUID) -> ApiAccessTokenRecord | None:
        """One token, or None when it is not in this tenant."""

    def find_by_hash(self, token_hash: str) -> ApiAccessTokenRecord | None:
        """Lookup by hash across tenants. Caller must not have switched to the RLS role yet."""

    def count_active(self, *, tenant_id: UUID, user_id: UUID, now: datetime) -> int:
        """Tokens that are neither revoked nor expired."""

    def add(self, token: NewApiAccessToken, *, owner_email: str, owner_display_name: str) -> ApiAccessTokenRecord:
        """Insert a token and record that it was created."""

    def revoke(
        self,
        *,
        tenant_id: UUID,
        token_id: UUID,
        revoked_at: datetime,
        revoked_by_user_id: UUID,
    ) -> ApiAccessTokenRecord | None:
        """Mark a token revoked. Returns None when it does not exist. Already-revoked is unchanged."""

    def touch_last_used(self, *, tenant_id: UUID, token_id: UUID, used_at: datetime) -> None:
        """Record a successful authentication."""
