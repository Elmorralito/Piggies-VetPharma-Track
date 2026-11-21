"""Verify Cognito ID tokens (JWKS) for the platform identity exchange path."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import jwt
from jwt import PyJWKClient

from piggies_vetpharma_track.domain.identity.display_name import is_usable_display_name
from piggies_vetpharma_track.domain.identity.errors import ExternalLoginRejectedError
from piggies_vetpharma_track.domain.identity.external_login import (
    COGNITO_PROVIDER,
    canonical_issuer,
    normalize_email,
)


@dataclass(frozen=True, slots=True)
class VerifiedCognitoIdentity:
    """Cognito user pool claims used for the tenant-choice ticket."""

    issuer: str
    subject: str
    email: str
    profile_name: str | None = None


class CognitoIdTokenVerifier:
    """Validate a Cognito ID token against the configured issuer and audience."""

    def __init__(self, *, issuer: str, client_id: str) -> None:
        self._issuer = issuer.rstrip("/")
        self._client_id = client_id.strip()
        self._jwks = PyJWKClient(f"{self._issuer}/.well-known/jwks.json", cache_keys=True)

    def verify(self, id_token: str) -> VerifiedCognitoIdentity:
        """Return subject + email, or raise ExternalLoginRejectedError."""
        if not self._issuer or not self._client_id:
            raise ExternalLoginRejectedError("cognito_disabled")
        token = id_token.strip()
        if not token:
            raise ExternalLoginRejectedError("bad_token")
        try:
            signing_key = self._jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._client_id,
                issuer=self._issuer,
                options={"require": ["exp", "iss", "sub", "token_use"]},
            )
        except jwt.PyJWTError as exc:
            raise ExternalLoginRejectedError("bad_token") from exc
        if claims.get("token_use") != "id":
            raise ExternalLoginRejectedError("bad_token")
        issuer = canonical_issuer(COGNITO_PROVIDER, str(claims.get("iss", "")))
        subject = str(claims.get("sub", "")).strip()
        email = normalize_email(str(claims.get("email", "")))
        if issuer is None or not subject:
            raise ExternalLoginRejectedError("bad_issuer")
        if not email or "@" not in email:
            raise ExternalLoginRejectedError("private_email")
        # Required: empty selection tickets can request tenant access by email.
        # Cognito Google/GitHub IdPs must map ``email_verified`` (see FEDERATION.md).
        if not _claim_email_verified(claims.get("email_verified")):
            raise ExternalLoginRejectedError("unverified_email")
        profile_name = _profile_name(claims)
        return VerifiedCognitoIdentity(
            issuer=issuer,
            subject=subject,
            email=email,
            profile_name=profile_name,
        )


def _claim_email_verified(raw: object) -> bool:
    """Accept Cognito bool or stringified true (federated IdP attribute maps vary)."""
    if raw is True:
        return True
    return bool(isinstance(raw, str) and raw.strip().lower() in {"true", "1"})


def _profile_name(claims: dict[str, object]) -> str | None:
    """Pick a human name from Cognito claims; never adopt ``Google_<sub>`` usernames."""
    for key in ("name", "preferred_username"):
        raw = claims.get(key)
        if isinstance(raw, str) and is_usable_display_name(raw):
            return raw.strip()[:255]
    given = claims.get("given_name")
    family = claims.get("family_name")
    if isinstance(given, str) or isinstance(family, str):
        composed = f"{str(given or '').strip()} {str(family or '').strip()}".strip()
        if is_usable_display_name(composed):
            return composed[:255]
    # ``cognito:username`` for Google federation is almost always ``Google_<sub>``.
    raw_username = claims.get("cognito:username")
    if isinstance(raw_username, str) and is_usable_display_name(raw_username):
        return raw_username.strip()[:255]
    return None


@lru_cache(maxsize=4)
def cognito_verifier(issuer: str, client_id: str) -> CognitoIdTokenVerifier:
    """Cache JWKS clients per issuer/audience pair."""
    return CognitoIdTokenVerifier(issuer=issuer, client_id=client_id)
