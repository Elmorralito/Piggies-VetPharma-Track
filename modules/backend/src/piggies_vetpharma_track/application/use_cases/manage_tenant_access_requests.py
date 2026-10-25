"""Tenant-admin inbox for access requests."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.site_role_grant_repository import (
    SiteRoleGrantRepository,
    SiteRoleGrantWriter,
)
from piggies_vetpharma_track.application.ports.tenant_access_request_repository import (
    TenantAccessRequestRecord,
    TenantAccessRequestRepository,
)
from piggies_vetpharma_track.application.ports.tenant_user_repository import (
    CreateTenantUserRequest,
    TenantUserRepository,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.manage_tenant_users import provisional_display_name
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.external_login import normalize_email
from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN, SITE_SCOPED_ROLE_CODES


class AccessRequestNotFoundError(Exception):
    """Request missing or not in this tenant."""

    error_code = "ACCESS_REQUEST_NOT_FOUND"

    def __init__(self, *, details: dict[str, object] | None = None) -> None:
        self.message = "Access request not found"
        self.details = details or {}
        super().__init__(self.message)


class AccessRequestConflictError(Exception):
    """Request not pending or already decided."""

    error_code = "ACCESS_REQUEST_CONFLICT"

    def __init__(self, *, details: dict[str, object] | None = None) -> None:
        self.message = "Access request conflict"
        self.details = details or {}
        super().__init__(self.message)


@dataclass(frozen=True, slots=True)
class AccessRequestGrant:
    """Initial site role to assign on approve."""

    role_code: str
    site_id: UUID


@dataclass(frozen=True, slots=True)
class ListTenantAccessRequestsCommand:
    """List pending requests for the caller's tenant."""

    status: str | None = "pending"


class ListTenantAccessRequestsHandler:
    """tenant_admin inbox."""

    def __init__(
        self,
        *,
        requests: TenantAccessRequestRepository,
        grants: SiteRoleGrantRepository,
    ) -> None:
        self._requests = requests
        self._grants = grants

    def handle(
        self,
        context: AuthContext,
        command: ListTenantAccessRequestsCommand,
    ) -> tuple[TenantAccessRequestRecord, ...]:
        live = self._grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        assert_is_tenant_admin(live)
        return self._requests.list_for_tenant(tenant_id=context.tenant_id, status=command.status)


@dataclass(frozen=True, slots=True)
class DecideTenantAccessRequestCommand:
    """Approve or reject one request."""

    request_id: UUID
    decision: str  # approve | reject
    grants: tuple[AccessRequestGrant, ...] = ()
    note: str | None = None
    admin_label: str | None = None


class DecideTenantAccessRequestHandler:
    """Fulfil approve (create user + site roles) or reject. No tenant_admin via this path."""

    def __init__(
        self,
        *,
        requests: TenantAccessRequestRepository,
        users: TenantUserRepository,
        grants: SiteRoleGrantRepository,
        grant_writer: SiteRoleGrantWriter,
        passwords: PasswordHasher,
        uow: UnitOfWork,
    ) -> None:
        self._requests = requests
        self._users = users
        self._grants = grants
        self._grant_writer = grant_writer
        self._passwords = passwords
        self._uow = uow

    def handle(self, context: AuthContext, command: DecideTenantAccessRequestCommand) -> TenantAccessRequestRecord:
        live = self._grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        assert_is_tenant_admin(live)

        decision = command.decision.strip().lower()
        if decision not in {"approve", "reject"}:
            raise AuthorizationError(message="Invalid decision", details={"decision": command.decision})

        row = self._requests.get_for_tenant(tenant_id=context.tenant_id, request_id=command.request_id)
        if row is None:
            raise AccessRequestNotFoundError(details={"request_id": str(command.request_id)})
        if row.status != "pending":
            raise AccessRequestConflictError(details={"status": row.status})
        if row.expires_at <= datetime.now(UTC):
            raise AccessRequestConflictError(details={"status": "expired"})

        admin_email = normalize_email(context.email)
        if admin_email == normalize_email(row.requester_email):
            raise AuthorizationError(
                message="Cannot decide your own access request",
                details={"request_id": str(command.request_id)},
            )

        note = (command.note or "").strip()[:500] or None
        try:
            if decision == "reject":
                result = self._requests.mark_decided(
                    tenant_id=context.tenant_id,
                    request_id=command.request_id,
                    status="rejected",
                    decided_by_user_id=context.user_id,
                    decision_note=note,
                    decided_at=datetime.now(UTC),
                )
                self._uow.commit()
                return result

            grants = _validated_grants(command.grants)
            label = (command.admin_label or "").strip() or provisional_display_name(row.requester_email)
            if self._requests.email_is_member(tenant_id=context.tenant_id, email=row.requester_email):
                raise AccessRequestConflictError(details={"reason": "already_member"})

            user = self._users.create_user(
                tenant_id=context.tenant_id,
                request=CreateTenantUserRequest(
                    email=row.requester_email,
                    admin_label=label[:255],
                    display_name=provisional_display_name(row.requester_email),
                    display_name_provisional=True,
                    password_hash=self._passwords.hash(secrets.token_urlsafe(32)),
                    send_platform_invite=False,
                ),
            )
            for grant in grants:
                self._grant_writer.assign(
                    tenant_id=context.tenant_id,
                    user_id=user.id,
                    role_code=grant.role_code,
                    site_id=grant.site_id,
                )
            result = self._requests.mark_decided(
                tenant_id=context.tenant_id,
                request_id=command.request_id,
                status="approved",
                decided_by_user_id=context.user_id,
                decision_note=note,
                decided_at=datetime.now(UTC),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


def _validated_grants(grants: tuple[AccessRequestGrant, ...]) -> tuple[AccessRequestGrant, ...]:
    if not grants:
        raise AuthorizationError(
            message="Approve requires at least one site role grant",
            details={},
        )
    cleaned: list[AccessRequestGrant] = []
    seen: set[tuple[str, UUID]] = set()
    for grant in grants:
        code = grant.role_code.strip()
        if code == ROLE_TENANT_ADMIN or code not in SITE_SCOPED_ROLE_CODES:
            raise AuthorizationError(
                message="Access-request approve cannot grant this role",
                details={"role_code": code},
            )
        key = (code, grant.site_id)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(AccessRequestGrant(role_code=code, site_id=grant.site_id))
    return tuple(cleaned)
