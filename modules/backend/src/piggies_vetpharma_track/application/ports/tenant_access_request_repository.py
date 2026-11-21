"""Port for tenant join requests (access-request flow)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TenantAccessRequestRecord:  # pylint: disable=too-many-instance-attributes
    """One access request row."""

    id: UUID
    tenant_id: UUID
    requester_email: str
    requester_sub: str
    requester_iss: str
    requester_provider: str
    message: str | None
    status: str
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None
    decided_by_user_id: UUID | None
    decision_note: str | None


@dataclass(frozen=True, slots=True)
class TargetTenantRef:
    """Resolved target for an access request (internal only)."""

    tenant_id: UUID
    slug: str
    is_active: bool
    allow_access_requests: bool


class TenantAccessRequestRepository(Protocol):
    """Persist and query access requests."""

    def find_tenant_by_slug(self, *, slug: str) -> TargetTenantRef | None:
        """Resolve slug without implying existence to the caller."""

    def count_recent_by_sub(
        self,
        *,
        requester_sub: str,
        requester_iss: str,
        requester_provider: str,
        since: datetime,
    ) -> int:
        """Count requests created by this identity since ``since`` (rate limit)."""

    def find_pending(
        self,
        *,
        tenant_id: UUID,
        requester_sub: str,
        requester_iss: str,
        requester_provider: str,
    ) -> TenantAccessRequestRecord | None:
        """Return an open pending request for this identity in the tenant, if any."""

    def email_is_member(self, *, tenant_id: UUID, email: str) -> bool:
        """True when an app_user with this email already exists in the tenant."""

    def create_pending(
        self,
        *,
        tenant_id: UUID,
        requester_email: str,
        requester_sub: str,
        requester_iss: str,
        requester_provider: str,
        message: str | None,
        expires_at: datetime,
    ) -> TenantAccessRequestRecord:
        """Insert a pending request."""

    def list_for_tenant(
        self, *, tenant_id: UUID, status: str | None = "pending"
    ) -> tuple[TenantAccessRequestRecord, ...]:
        """Admin inbox listing."""

    def get_for_tenant(self, *, tenant_id: UUID, request_id: UUID) -> TenantAccessRequestRecord | None:
        """Load one request scoped to the tenant."""

    def mark_decided(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
        status: str,
        decided_by_user_id: UUID,
        decision_note: str | None,
        decided_at: datetime,
    ) -> TenantAccessRequestRecord:
        """Transition a pending request to approved/rejected."""
