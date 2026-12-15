"""Short-lived ticket used only to choose a tenant after identity is proved.

This is not a session. It has no tenant id and no roles, so the session validator
rejects it. A password proof cannot be redeemed as a social proof, or the reverse.
The allowed slugs are the only tenants the ticket can enter.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt

from piggies_vetpharma_track.application.ports.tenant_selection_token import TenantChoice, TenantSelection
from piggies_vetpharma_track.domain.identity.errors import InvalidTokenError, TokenExpiredError
from piggies_vetpharma_track.domain.identity.external_login import PROVIDERS
from piggies_vetpharma_track.infrastructure.config.settings import Settings

_TOKEN_USE = "tenant_select"
_TTL = timedelta(minutes=5)
PROOF_PASSWORD = "password"
PROOF_OAUTH = "oauth"


class JwtTenantSelectionTokenService:
    """Sign and read the tenant-choice ticket with the owned JWT secret."""

    def __init__(self, settings: Settings) -> None:
        self._secret = settings.jwt_secret_key.get_secret_value()
        self._algorithm = settings.jwt_algorithm
        self._issuer = settings.jwt_issuer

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
        """Return a 5-minute ticket naming the tenants this proof may enter.

        Password tickets must list ≥1 tenant. OAuth tickets may be empty so a
        verified identity with no memberships can still submit an access request.
        """
        if proof not in {PROOF_PASSWORD, PROOF_OAUTH}:
            raise InvalidTokenError()
        if proof == PROOF_PASSWORD and not tenants:
            raise InvalidTokenError()
        if proof == PROOF_OAUTH and not tenants and (not provider or not issuer or not subject):
            raise InvalidTokenError()
        now = datetime.now(UTC)
        payload: dict[str, Any] = {
            "token_use": _TOKEN_USE,
            "proof": proof,
            "email": email,
            "provider": provider,
            "eid_iss": issuer,
            "sub": subject or email,
            "tenants": [{"slug": choice.slug, "name": choice.name, "uid": str(choice.user_id)} for choice in tenants],
            "iat": now,
            "exp": now + _TTL,
            "iss": self._issuer,
        }
        if profile_name and profile_name.strip():
            payload["profile_name"] = profile_name.strip()[:255]
        return str(jwt.encode(payload, self._secret, algorithm=self._algorithm))

    def read(self, token: str) -> TenantSelection:
        """Return the ticket contents, or raise when it is not a live choice ticket."""
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "iss"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise TokenExpiredError() from exc
        except jwt.InvalidTokenError as exc:
            raise InvalidTokenError() from exc
        if payload.get("token_use") != _TOKEN_USE:
            raise InvalidTokenError()
        proof = payload.get("proof")
        if not isinstance(proof, str):
            raise InvalidTokenError()
        email = payload.get("email")
        provider = payload.get("provider")
        issuer = payload.get("eid_iss")
        subject = payload.get("sub")
        if not isinstance(email, str) or not email:
            raise InvalidTokenError()
        if not isinstance(provider, str) or not isinstance(issuer, str) or not isinstance(subject, str):
            raise InvalidTokenError()
        self._require_proof(proof, provider, issuer, subject)
        tenants = self._tenants(payload.get("tenants"))
        # Password proofs are always membership-bound; empty lists are only for OAuth access requests.
        if proof == PROOF_PASSWORD and not tenants:
            raise InvalidTokenError()
        raw_profile = payload.get("profile_name")
        profile_name = raw_profile.strip()[:255] if isinstance(raw_profile, str) and raw_profile.strip() else None
        return TenantSelection(
            proof=proof,
            email=email,
            provider=provider,
            issuer=issuer,
            subject=subject,
            tenants=tenants,
            profile_name=profile_name,
        )

    def _require_proof(self, proof: str, provider: str, issuer: str, subject: str) -> None:
        if proof == PROOF_PASSWORD:
            if provider or issuer:
                raise InvalidTokenError()
            return
        if proof == PROOF_OAUTH and provider in PROVIDERS and issuer and subject:
            return
        raise InvalidTokenError()

    def _tenants(self, raw_tenants: object) -> tuple[TenantChoice, ...]:
        if not isinstance(raw_tenants, list):
            raise InvalidTokenError()
        if not raw_tenants:
            return ()
        tenants: list[TenantChoice] = []
        for item in raw_tenants:
            if not isinstance(item, dict):
                raise InvalidTokenError()
            slug = item.get("slug")
            name = item.get("name")
            uid = item.get("uid")
            if not isinstance(slug, str) or not slug or not isinstance(name, str) or not name:
                raise InvalidTokenError()
            try:
                user_id = UUID(str(uid))
            except (TypeError, ValueError) as exc:
                raise InvalidTokenError() from exc
            tenants.append(TenantChoice(slug=slug, name=name, user_id=user_id))
        return tuple(tenants)
