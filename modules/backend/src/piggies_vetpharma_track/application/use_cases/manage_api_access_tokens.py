"""Create, list, and revoke personal API access tokens."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from piggies_vetpharma_track.application.ports.api_access_token_repository import (
    ApiAccessTokenRecord,
    ApiAccessTokenRepository,
    NewApiAccessToken,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.domain.identity.api_access_token import (
    DEFAULT_EXPIRES_IN_DAYS,
    MAX_ACTIVE_TOKENS,
    MAX_EXPIRES_IN_DAYS,
    MIN_EXPIRES_IN_DAYS,
    mint_api_access_token,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import (
    assert_is_tenant_admin,
    has_api_token_permission,
)
from piggies_vetpharma_track.domain.identity.errors import (
    ApiTokenLimitError,
    ApiTokenNotFoundError,
    AuthorizationError,
)
from piggies_vetpharma_track.domain.identity.permissions import API_TOKENS_MANAGE


@dataclass(frozen=True, slots=True)
class ApiAccessTokenView:  # pylint: disable=too-many-instance-attributes
    """Token metadata safe to show again. Never includes the secret."""

    id: UUID
    name: str
    token_prefix: str
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    status: Literal["active", "expired", "revoked"]
    owner_user_id: UUID
    owner_email: str
    owner_display_name: str


@dataclass(frozen=True, slots=True)
class CreatedApiAccessToken:
    """First response after create. ``secret`` is shown once."""

    token: ApiAccessTokenView
    secret: str


@dataclass(frozen=True, slots=True)
class CreateApiAccessTokenCommand:
    """Name and lifetime for a new token. Days default to 90 and cannot exceed 365."""

    name: str
    expires_in_days: int = DEFAULT_EXPIRES_IN_DAYS


def token_status(record: ApiAccessTokenRecord, now: datetime) -> Literal["active", "expired", "revoked"]:
    """revoked, expired, or active. Revoked wins over expiry."""
    if record.revoked_at is not None:
        return "revoked"
    expires_at = record.expires_at if record.expires_at.tzinfo else record.expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        return "expired"
    return "active"


def _view(record: ApiAccessTokenRecord, now: datetime) -> ApiAccessTokenView:
    return ApiAccessTokenView(
        id=record.id,
        name=record.name,
        token_prefix=record.token_prefix,
        created_at=record.created_at,
        expires_at=record.expires_at,
        last_used_at=record.last_used_at,
        revoked_at=record.revoked_at,
        status=token_status(record, now),
        owner_user_id=record.user_id,
        owner_email=record.owner_email,
        owner_display_name=record.owner_display_name,
    )


class ManageApiAccessTokensHandler:
    """Own-token management for holders of the permission, and tenant-wide revoke for admins."""

    def __init__(self, *, tokens: ApiAccessTokenRepository, grants: SiteRoleGrantRepository) -> None:
        self._tokens = tokens
        self._grants = grants

    def list_own(self, context: AuthContext) -> tuple[ApiAccessTokenView, ...]:
        """Tokens belonging to the caller. Requires the permission (or organization admin)."""
        self._require_permission(context)
        now = datetime.now(UTC)
        rows = self._tokens.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        return tuple(_view(row, now) for row in rows)

    def create(self, context: AuthContext, command: CreateApiAccessTokenCommand) -> CreatedApiAccessToken:
        """Mint a token. The plaintext is returned and not stored."""
        self._require_permission(context)
        name = command.name.strip()
        if not name or len(name) > 80:
            raise AuthorizationError("Token name must be 1–80 characters")
        days = command.expires_in_days
        if days < MIN_EXPIRES_IN_DAYS or days > MAX_EXPIRES_IN_DAYS:
            raise AuthorizationError("Token lifetime must be between 1 and 365 days")
        now = datetime.now(UTC)
        active = self._tokens.count_active(tenant_id=context.tenant_id, user_id=context.user_id, now=now)
        if active >= MAX_ACTIVE_TOKENS:
            raise ApiTokenLimitError()
        secret, prefix, digest = mint_api_access_token()
        record = self._tokens.add(
            NewApiAccessToken(
                id=uuid4(),
                tenant_id=context.tenant_id,
                user_id=context.user_id,
                name=name,
                token_prefix=prefix,
                token_hash=digest,
                created_at=now,
                expires_at=now + timedelta(days=days),
            ),
            owner_email=context.email,
            owner_display_name="",
        )
        return CreatedApiAccessToken(token=_view(record, now), secret=secret)

    def revoke_own(self, context: AuthContext, token_id: UUID) -> ApiAccessTokenView:
        """Revoke one of the caller's tokens. Revoking twice returns the same row."""
        self._require_permission(context)
        current = self._tokens.get(tenant_id=context.tenant_id, token_id=token_id)
        if current is None or current.user_id != context.user_id:
            raise ApiTokenNotFoundError()
        return self._revoke(context, current)

    def list_tenant(self, context: AuthContext) -> tuple[ApiAccessTokenView, ...]:
        """Every token in the organization. Organization admin only."""
        self._require_admin(context)
        now = datetime.now(UTC)
        rows = self._tokens.list_for_tenant(tenant_id=context.tenant_id)
        return tuple(_view(row, now) for row in rows)

    def revoke_any(self, context: AuthContext, token_id: UUID) -> ApiAccessTokenView:
        """Revoke any token in the organization. Does not create tokens for other people."""
        self._require_admin(context)
        current = self._tokens.get(tenant_id=context.tenant_id, token_id=token_id)
        if current is None:
            raise ApiTokenNotFoundError()
        return self._revoke(context, current)

    def _revoke(self, context: AuthContext, current: ApiAccessTokenRecord) -> ApiAccessTokenView:
        now = datetime.now(UTC)
        if current.revoked_at is not None:
            return _view(current, now)
        updated = self._tokens.revoke(
            tenant_id=context.tenant_id,
            token_id=current.id,
            revoked_at=now,
            revoked_by_user_id=context.user_id,
        )
        if updated is None:
            raise ApiTokenNotFoundError()
        return _view(updated, now)

    def _require_permission(self, context: AuthContext) -> None:
        grants = self._grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        stored = self._grants.stored_permissions(tenant_id=context.tenant_id)
        if has_api_token_permission(grants, stored):
            return
        raise AuthorizationError(
            "API access token permission is required",
            details={"permission": API_TOKENS_MANAGE},
        )

    def _require_admin(self, context: AuthContext) -> None:
        grants = self._grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        assert_is_tenant_admin(grants)
