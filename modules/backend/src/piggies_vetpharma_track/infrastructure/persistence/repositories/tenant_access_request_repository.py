"""SQLAlchemy adapter for tenant access requests."""

from __future__ import annotations

import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.tenant_access_request_repository import (
    TargetTenantRef,
    TenantAccessRequestRecord,
)
from piggies_vetpharma_track.domain.identity.external_login import normalize_email
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, TenantAccessRequest
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context


def _to_record(row: TenantAccessRequest) -> TenantAccessRequestRecord:
    return TenantAccessRequestRecord(
        id=row.id,
        tenant_id=row.tenant_id,
        requester_email=row.requester_email,
        requester_sub=row.requester_sub,
        requester_iss=row.requester_iss,
        requester_provider=row.requester_provider,
        message=row.message,
        status=row.status,
        created_at=row.created_at,
        expires_at=row.expires_at,
        decided_at=row.decided_at,
        decided_by_user_id=row.decided_by_user_id,
        decision_note=row.decision_note,
    )


class SqlAlchemyTenantAccessRequestRepository:
    """Access-request persistence. Bind tenant RLS before scoped reads/writes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _bind_tenant(self, tenant_id: UUID) -> None:
        set_tenant_rls_context(self._session, tenant_id)

    def find_tenant_by_slug(self, *, slug: str) -> TargetTenantRef | None:
        statement = select(Tenant).where(func.lower(Tenant.slug) == slug.lower())
        row = self._session.execute(statement).scalar_one_or_none()
        if row is None:
            return None
        return TargetTenantRef(
            tenant_id=row.id,
            slug=row.slug,
            is_active=bool(row.is_active),
            allow_access_requests=bool(row.allow_access_requests),
        )

    def count_recent_by_sub(
        self,
        *,
        requester_sub: str,
        requester_iss: str,
        requester_provider: str,
        since: datetime,
    ) -> int:
        """Count recent rows for this provider/issuer/subject under the current RLS bind.

        Callers must bind the target tenant first. Cross-tenant probing is
        throttled separately via the HTTP attempt rate limit.
        """
        statement = (
            select(func.count())
            .select_from(TenantAccessRequest)
            .where(
                TenantAccessRequest.requester_sub == requester_sub,
                TenantAccessRequest.requester_iss == requester_iss,
                TenantAccessRequest.requester_provider == requester_provider,
                TenantAccessRequest.created_at >= since,
            )
        )
        return int(self._session.execute(statement).scalar_one())

    def find_pending(
        self,
        *,
        tenant_id: UUID,
        requester_sub: str,
        requester_iss: str,
        requester_provider: str,
    ) -> TenantAccessRequestRecord | None:
        self._bind_tenant(tenant_id)
        statement = select(TenantAccessRequest).where(
            TenantAccessRequest.tenant_id == tenant_id,
            TenantAccessRequest.requester_sub == requester_sub,
            TenantAccessRequest.requester_iss == requester_iss,
            TenantAccessRequest.requester_provider == requester_provider,
            TenantAccessRequest.status == "pending",
        )
        row = self._session.execute(statement).scalar_one_or_none()
        return _to_record(row) if row is not None else None

    def email_is_member(self, *, tenant_id: UUID, email: str) -> bool:
        self._bind_tenant(tenant_id)
        normalized = normalize_email(email)
        statement = select(AppUser.id).where(
            AppUser.tenant_id == tenant_id,
            func.lower(AppUser.email) == normalized,
        )
        return self._session.execute(statement).scalar_one_or_none() is not None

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
        self._bind_tenant(tenant_id)
        request_id = uuid.uuid4()
        row = TenantAccessRequest(
            tenant_id=tenant_id,
            id=request_id,
            requester_email=normalize_email(requester_email),
            requester_sub=requester_sub,
            requester_iss=requester_iss,
            requester_provider=requester_provider,
            message=message,
            status="pending",
            expires_at=expires_at,
        )
        self._session.add(row)
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="identity.access_request_created",
            aggregate_type="tenant_access_request",
            aggregate_id=request_id,
            payload={
                "request_id": str(request_id),
                "requester_email": row.requester_email,
            },
        )
        return _to_record(row)

    def list_for_tenant(
        self,
        *,
        tenant_id: UUID,
        status: str | None = "pending",
    ) -> tuple[TenantAccessRequestRecord, ...]:
        self._bind_tenant(tenant_id)
        statement = select(TenantAccessRequest).where(TenantAccessRequest.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(TenantAccessRequest.status == status)
        statement = statement.order_by(TenantAccessRequest.created_at.desc())
        rows = self._session.execute(statement).scalars().all()
        return tuple(_to_record(row) for row in rows)

    def get_for_tenant(self, *, tenant_id: UUID, request_id: UUID) -> TenantAccessRequestRecord | None:
        self._bind_tenant(tenant_id)
        statement = select(TenantAccessRequest).where(
            TenantAccessRequest.tenant_id == tenant_id,
            TenantAccessRequest.id == request_id,
        )
        row = self._session.execute(statement).scalar_one_or_none()
        return _to_record(row) if row is not None else None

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
        self._bind_tenant(tenant_id)
        statement = select(TenantAccessRequest).where(
            TenantAccessRequest.tenant_id == tenant_id,
            TenantAccessRequest.id == request_id,
        )
        row = self._session.execute(statement).scalar_one()
        row.status = status
        row.decided_at = decided_at
        row.decided_by_user_id = decided_by_user_id
        row.decision_note = decision_note
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="identity.access_request_decided",
            aggregate_type="tenant_access_request",
            aggregate_id=request_id,
            payload={
                "request_id": str(request_id),
                "status": status,
                "decided_by_user_id": str(decided_by_user_id),
            },
        )
        return _to_record(row)
