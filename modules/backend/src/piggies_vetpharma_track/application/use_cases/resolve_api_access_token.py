"""Turn a personal API token into the same AuthContext a session JWT produces."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from piggies_vetpharma_track.application.ports.api_access_token_repository import ApiAccessTokenRepository
from piggies_vetpharma_track.application.ports.membership_status import MembershipStatusReader
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.domain.identity.api_access_token import (
    api_token_hash_matches,
    hash_api_access_token,
    is_api_access_token,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import has_api_token_permission
from piggies_vetpharma_track.domain.identity.errors import (
    ApiTokenExpiredError,
    ApiTokenPermissionRevokedError,
    ApiTokenRevokedError,
    InvalidTokenError,
    MembershipInactiveError,
)

_TOUCH_INTERVAL = timedelta(minutes=1)


class ResolveApiAccessTokenHandler:
    """Authenticate ``vpt_`` bearer tokens from the current grants of their owner.

    ``find_by_hash`` must run before the session switches to the row-level-security
    role, because the tenant id is not known until the row is found.
    """

    def __init__(
        self,
        *,
        tokens: ApiAccessTokenRepository,
        grants: SiteRoleGrantRepository,
        memberships: MembershipStatusReader,
        bind_tenant: Callable[[UUID], None] | None = None,
    ) -> None:
        self._tokens = tokens
        self._grants = grants
        self._memberships = memberships
        self._bind_tenant = bind_tenant

    def handle(self, token: str | None) -> AuthContext:
        """Reject missing, unknown, revoked, expired, and permission-less tokens."""
        presented = (token or "").strip()
        if not is_api_access_token(presented):
            raise InvalidTokenError("Missing access token")
        digest = hash_api_access_token(presented)
        record = self._tokens.find_by_hash(digest)
        if not api_token_hash_matches(None if record is None else record.token_hash, digest):
            raise InvalidTokenError("Invalid access token")
        assert record is not None

        now = datetime.now(UTC)
        if record.revoked_at is not None:
            raise ApiTokenRevokedError()
        expires_at = record.expires_at if record.expires_at.tzinfo else record.expires_at.replace(tzinfo=UTC)
        if expires_at <= now:
            raise ApiTokenExpiredError()
        if self._bind_tenant is not None:
            self._bind_tenant(record.tenant_id)

        gate = self._memberships.load(tenant_id=record.tenant_id, user_id=record.user_id)
        if gate is None or not gate.is_active:
            raise MembershipInactiveError()

        live_grants = self._grants.list_for_user(tenant_id=record.tenant_id, user_id=record.user_id)
        stored = self._grants.stored_permissions(tenant_id=record.tenant_id)
        if not has_api_token_permission(live_grants, stored):
            raise ApiTokenPermissionRevokedError()

        last_used = record.last_used_at
        if last_used is not None and last_used.tzinfo is None:
            last_used = last_used.replace(tzinfo=UTC)
        if last_used is None or now - last_used >= _TOUCH_INTERVAL:
            self._tokens.touch_last_used(tenant_id=record.tenant_id, token_id=record.id, used_at=now)

        role_codes = tuple(sorted({grant.role_code for grant in live_grants}))
        return AuthContext(
            tenant_id=record.tenant_id,
            user_id=record.user_id,
            email=record.owner_email,
            role_codes=role_codes,
            site_role_grants=live_grants,
        )
