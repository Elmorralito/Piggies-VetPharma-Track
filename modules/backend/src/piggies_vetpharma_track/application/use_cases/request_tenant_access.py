"""Submit a tenant join request from the select-tenant screen (anti-enumeration)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from piggies_vetpharma_track.application.ports.tenant_access_request_repository import (
    TenantAccessRequestRepository,
)
from piggies_vetpharma_track.application.ports.tenant_selection_token import TenantSelectionTokenService
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.domain.identity.errors import (
    ExternalLoginRejectedError,
    InvalidTokenError,
    TokenExpiredError,
)
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import PROOF_OAUTH, PROOF_PASSWORD

_SLUG_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,98}[a-z0-9])?$")
_MAX_MESSAGE = 500
_MAX_REQUESTS_PER_HOUR = 5
_TTL = timedelta(days=7)


@dataclass(frozen=True, slots=True)
class RequestTenantAccessCommand:
    """Slug + optional message; identity comes only from the selection ticket."""

    selection_token: str
    tenant_slug: str
    message: str | None = None


@dataclass(frozen=True, slots=True)
class RequestTenantAccessResult:
    """Uniform client result — never reveals whether the tenant exists."""

    accepted: bool = True


class RequestTenantAccessHandler:
    """Queue a pending request when safe; always return the same accepted shape."""

    def __init__(
        self,
        *,
        requests: TenantAccessRequestRepository,
        selection_tokens: TenantSelectionTokenService,
        uow: UnitOfWork,
    ) -> None:
        self._requests = requests
        self._selection_tokens = selection_tokens
        self._uow = uow

    def handle(self, command: RequestTenantAccessCommand) -> RequestTenantAccessResult:
        """Fail closed on bad tickets; otherwise never leak tenant existence."""
        try:
            selection = self._selection_tokens.read(command.selection_token)
        except (InvalidTokenError, TokenExpiredError) as exc:
            raise ExternalLoginRejectedError("bad_selection") from exc
        # Password tickets always name ≥1 tenant. OAuth may be empty (first request).
        if selection.proof == PROOF_PASSWORD:
            if not selection.tenants:
                raise ExternalLoginRejectedError("bad_selection")
            provider = "password"
            issuer = ""
            subject = selection.email
        elif selection.proof == PROOF_OAUTH and selection.subject:
            provider = selection.provider
            issuer = selection.issuer
            subject = selection.subject
        else:
            raise ExternalLoginRejectedError("bad_selection")

        slug = command.tenant_slug.strip().lower()
        if not _SLUG_RE.fullmatch(slug):
            return RequestTenantAccessResult()
        if any(choice.slug.lower() == slug for choice in selection.tenants):
            # Already eligible — silent success (no oracle).
            return RequestTenantAccessResult()

        message = _sanitize_message(command.message)
        since = datetime.now(UTC) - timedelta(hours=1)
        try:
            target = self._requests.find_tenant_by_slug(slug=slug)
            if target is None or not target.is_active or not target.allow_access_requests:
                self._uow.commit()
                return RequestTenantAccessResult()

            # Bind tenant RLS before membership / pending / create (FORCE RLS).
            if (
                self._requests.email_is_member(tenant_id=target.tenant_id, email=selection.email)
                or self._requests.find_pending(
                    tenant_id=target.tenant_id,
                    requester_sub=subject,
                    requester_iss=issuer,
                    requester_provider=provider,
                )
                is not None
                or self._requests.count_recent_by_sub(
                    requester_sub=subject,
                    requester_iss=issuer,
                    requester_provider=provider,
                    since=since,
                )
                >= _MAX_REQUESTS_PER_HOUR
            ):
                self._uow.commit()
                return RequestTenantAccessResult()

            self._requests.create_pending(
                tenant_id=target.tenant_id,
                requester_email=selection.email,
                requester_sub=subject,
                requester_iss=issuer,
                requester_provider=provider,
                message=message,
                expires_at=datetime.now(UTC) + _TTL,
            )
            self._uow.commit()
        except IntegrityError:
            # Concurrent duplicate pending — same generic acceptance.
            self._uow.rollback()
            return RequestTenantAccessResult()
        except Exception:
            self._uow.rollback()
            raise
        return RequestTenantAccessResult()


def _sanitize_message(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = "".join(ch for ch in raw.strip() if ch.isprintable() or ch in "\n\t")
    cleaned = cleaned.strip()
    if not cleaned:
        return None
    return cleaned[:_MAX_MESSAGE]
