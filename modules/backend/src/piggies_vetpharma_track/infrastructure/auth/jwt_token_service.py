"""Owned JWT access-token adapter. External IdPs never become this session token."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt

from piggies_vetpharma_track.domain.identity.auth_context import (
    AuthContext,
    IssuedAccessToken,
    SiteRoleGrant,
)
from piggies_vetpharma_track.domain.identity.errors import InvalidTokenError, TokenExpiredError
from piggies_vetpharma_track.infrastructure.config.settings import Settings

_CLAIM_TENANT = "tid"
_CLAIM_EMAIL = "email"
_CLAIM_ROLES = "roles"
_CLAIM_SITE_ROLES = "site_roles"


class JwtAccessTokenService:
    """Sign and validate HS256 JWTs that embed tenant, user, and role context."""

    def __init__(self, settings: Settings) -> None:
        self._secret = settings.jwt_secret_key
        self._algorithm = settings.jwt_algorithm
        self._expire_minutes = settings.jwt_expire_minutes
        self._issuer = settings.jwt_issuer

    def issue(self, context: AuthContext) -> IssuedAccessToken:
        """Embed AuthContext claims and return a signed bearer token."""
        now = datetime.now(UTC)
        expires_at = now + timedelta(minutes=self._expire_minutes)
        expires_in_seconds = int((expires_at - now).total_seconds())
        payload: dict[str, Any] = {
            "sub": str(context.user_id),
            _CLAIM_TENANT: str(context.tenant_id),
            _CLAIM_EMAIL: context.email,
            _CLAIM_ROLES: list(context.role_codes),
            _CLAIM_SITE_ROLES: [
                {"role": grant.role_code, "site_id": str(grant.site_id)} for grant in context.site_role_grants
            ],
            "iat": now,
            "exp": expires_at,
            "iss": self._issuer,
        }
        token = jwt.encode(payload, self._secret, algorithm=self._algorithm)
        return IssuedAccessToken(
            access_token=token,
            token_type="bearer",
            expires_in_seconds=expires_in_seconds,
            context=context,
        )

    def validate(self, token: str) -> AuthContext:
        """Validate signature, issuer, and expiry; rebuild AuthContext from claims."""
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "iss", _CLAIM_TENANT]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise TokenExpiredError() from exc
        except jwt.InvalidTokenError as exc:
            raise InvalidTokenError() from exc

        try:
            user_id = UUID(str(payload["sub"]))
            tenant_id = UUID(str(payload[_CLAIM_TENANT]))
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidTokenError("Token claims are incomplete") from exc

        email = payload.get(_CLAIM_EMAIL)
        if not isinstance(email, str) or not email:
            raise InvalidTokenError("Token claims are incomplete")

        roles_raw = payload.get(_CLAIM_ROLES, [])
        if not isinstance(roles_raw, list) or not all(isinstance(code, str) for code in roles_raw):
            raise InvalidTokenError("Token role claims are invalid")

        site_role_grants = _parse_site_role_grants(payload.get(_CLAIM_SITE_ROLES, []))

        return AuthContext(
            tenant_id=tenant_id,
            user_id=user_id,
            email=email,
            role_codes=tuple(roles_raw),
            site_role_grants=site_role_grants,
        )


def _parse_site_role_grants(raw: object) -> tuple[SiteRoleGrant, ...]:
    """Parse ``site_roles`` claims; missing/empty means no site grants (fail closed)."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise InvalidTokenError("Token site role claims are invalid")

    grants: list[SiteRoleGrant] = []
    for item in raw:
        if not isinstance(item, dict):
            raise InvalidTokenError("Token site role claims are invalid")
        role_code = item.get("role")
        site_raw = item.get("site_id")
        if not isinstance(role_code, str) or not role_code:
            raise InvalidTokenError("Token site role claims are invalid")
        try:
            site_id = UUID(str(site_raw))
        except (TypeError, ValueError) as exc:
            raise InvalidTokenError("Token site role claims are invalid") from exc
        grants.append(SiteRoleGrant(role_code=role_code, site_id=site_id))
    return tuple(grants)
