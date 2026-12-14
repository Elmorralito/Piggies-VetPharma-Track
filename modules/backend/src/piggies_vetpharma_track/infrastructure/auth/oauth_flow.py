"""OAuth authorize URLs and authorization-code redemption for Google and GitHub."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWK

from piggies_vetpharma_track.application.ports.oauth_client import (
    OAuthClientConfig,
    OAuthVerificationError,
    RedeemOAuthCodeCommand,
    VerifiedExternalIdentity,
)
from piggies_vetpharma_track.domain.identity.external_login import (
    GITHUB_ISSUER,
    GITHUB_PROVIDER,
    GOOGLE_ISSUER,
    GOOGLE_PROVIDER,
    canonical_issuer,
    is_github_private_email,
    normalize_email,
)
from piggies_vetpharma_track.infrastructure.config.settings import Settings, parse_redirect_allowlist

_GOOGLE_AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
_GOOGLE_JWKS = "https://www.googleapis.com/oauth2/v3/certs"
_GITHUB_AUTHORIZE = "https://github.com/login/oauth/authorize"
_GITHUB_TOKEN = "https://github.com/login/oauth/access_token"
_GITHUB_USER = "https://api.github.com/user"
_GITHUB_EMAILS = "https://api.github.com/user/emails"
_USER_AGENT = "piggies-vetpharma-track"


def oauth_provider_configs(settings: Settings) -> dict[str, OAuthClientConfig]:
    """Return enabled providers. Missing config is omitted, not a half-open provider."""
    configs: dict[str, OAuthClientConfig] = {}
    google = _config(
        provider=GOOGLE_PROVIDER,
        issuer=GOOGLE_ISSUER,
        client_id=settings.google_oauth_client_id,
        client_secret=settings.google_oauth_client_secret.get_secret_value(),
        redirect_uris=settings.google_oauth_redirect_uris,
    )
    github = _config(
        provider=GITHUB_PROVIDER,
        issuer=GITHUB_ISSUER,
        client_id=settings.github_oauth_client_id,
        client_secret=settings.github_oauth_client_secret.get_secret_value(),
        redirect_uris=settings.github_oauth_redirect_uris,
    )
    if google is not None:
        configs[GOOGLE_PROVIDER] = google
    if github is not None:
        configs[GITHUB_PROVIDER] = github
    return configs


def _config(
    *,
    provider: str,
    issuer: str,
    client_id: str,
    client_secret: str,
    redirect_uris: str,
) -> OAuthClientConfig | None:
    if not client_id.strip():
        return None
    return OAuthClientConfig(
        provider=provider,
        client_id=client_id.strip(),
        client_secret=client_secret.strip(),
        redirect_uris=parse_redirect_allowlist(redirect_uris),
        issuer=issuer,
    )


class ProviderAuthorizationUrlBuilder:
    """Authorize URLs for Google OpenID Connect and GitHub OAuth. No client secret."""

    def build(
        self,
        *,
        provider: str,
        client_id: str,
        redirect_uri: str,
        state: str,
        nonce: str,
        code_challenge: str,
    ) -> str:
        """Return the provider authorize URL."""
        if provider == GOOGLE_PROVIDER:
            query = urlencode(
                {
                    "client_id": client_id,
                    "redirect_uri": redirect_uri,
                    "response_type": "code",
                    "scope": "openid email",
                    "state": state,
                    "nonce": nonce,
                    "code_challenge": code_challenge,
                    "code_challenge_method": "S256",
                },
            )
            return f"{_GOOGLE_AUTHORIZE}?{query}"
        if provider == GITHUB_PROVIDER:
            query = urlencode(
                {
                    "client_id": client_id,
                    "redirect_uri": redirect_uri,
                    "scope": "read:user user:email",
                    "state": state,
                    "code_challenge": code_challenge,
                    "code_challenge_method": "S256",
                    "allow_signup": "false",
                },
            )
            return f"{_GITHUB_AUTHORIZE}?{query}"
        raise OAuthVerificationError("provider_disabled")


class HttpxOAuthIdentityVerifier:
    """Exchange a code with the provider and validate the identity proof."""

    def __init__(self, *, providers: dict[str, OAuthClientConfig], client: httpx.Client) -> None:
        self._providers = providers
        self._client = client

    def redeem(self, command: RedeemOAuthCodeCommand) -> VerifiedExternalIdentity:
        """Redeem the code. Failures raise OAuthVerificationError without token material."""
        config = self._providers.get(command.provider)
        if config is None:
            raise OAuthVerificationError("provider_disabled")
        if command.provider == GOOGLE_PROVIDER:
            return self._redeem_google(command, config)
        if command.provider == GITHUB_PROVIDER:
            return self._redeem_github(command, config)
        raise OAuthVerificationError("provider_disabled")

    def _redeem_google(self, command: RedeemOAuthCodeCommand, config: OAuthClientConfig) -> VerifiedExternalIdentity:
        token_body = self._post_form(
            _GOOGLE_TOKEN,
            {
                "grant_type": "authorization_code",
                "code": command.code,
                "code_verifier": command.code_verifier,
                "client_id": config.client_id,
                "client_secret": config.client_secret,
                "redirect_uri": command.redirect_uri,
            },
        )
        id_token = token_body.get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise OAuthVerificationError("bad_token")
        jwks = self._get_json(_GOOGLE_JWKS)
        claims = verify_google_id_token(
            id_token,
            jwks=jwks,
            audience=config.client_id,
            nonce=command.nonce,
        )
        return VerifiedExternalIdentity(
            provider=GOOGLE_PROVIDER,
            issuer=str(claims["iss"]),
            subject=str(claims["sub"]),
            email=str(claims["email"]),
        )

    def _redeem_github(self, command: RedeemOAuthCodeCommand, config: OAuthClientConfig) -> VerifiedExternalIdentity:
        token_body = self._post_form(
            _GITHUB_TOKEN,
            {
                "client_id": config.client_id,
                "client_secret": config.client_secret,
                "code": command.code,
                "redirect_uri": command.redirect_uri,
                "code_verifier": command.code_verifier,
            },
            headers={"Accept": "application/json", "User-Agent": _USER_AGENT},
        )
        access_token = token_body.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise OAuthVerificationError("bad_token")
        user = self._get_json(
            _GITHUB_USER,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
                "User-Agent": _USER_AGENT,
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        emails = self._get_json(
            _GITHUB_EMAILS,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
                "User-Agent": _USER_AGENT,
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        subject = user.get("id")
        if not isinstance(subject, int) or isinstance(subject, bool):
            raise OAuthVerificationError("bad_token")
        email = select_github_primary_email(emails)
        if command.nonce.strip() == "":
            raise OAuthVerificationError("bad_nonce")
        return VerifiedExternalIdentity(
            provider=GITHUB_PROVIDER,
            issuer=GITHUB_ISSUER,
            subject=str(subject),
            email=email,
        )

    def _post_form(self, url: str, data: dict[str, str], headers: dict[str, str] | None = None) -> dict[str, Any]:
        try:
            response = self._client.post(url, data=data, headers=headers or {"Accept": "application/json"})
        except httpx.HTTPError as exc:
            raise OAuthVerificationError("bad_token") from exc
        return _json_object(response)

    def _get_json(self, url: str, headers: dict[str, str] | None = None) -> Any:
        try:
            response = self._client.get(url, headers=headers)
        except httpx.HTTPError as exc:
            raise OAuthVerificationError("bad_token") from exc
        if response.status_code != 200:
            raise OAuthVerificationError("bad_token")
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise OAuthVerificationError("bad_token") from exc


def verify_google_id_token(
    id_token: str,
    *,
    jwks: Any,
    audience: str,
    nonce: str,
) -> dict[str, Any]:
    """Validate a Google ID token. Raises OAuthVerificationError with a stable reason."""
    claims = _decode_google_id_token(id_token, jwks=jwks, audience=audience)
    return _accepted_google_claims(claims, nonce)


def _decode_google_id_token(id_token: str, *, jwks: Any, audience: str) -> dict[str, Any]:
    public_key = _google_public_key(id_token, jwks)
    try:
        claims = jwt.decode(
            id_token,
            public_key,
            algorithms=["RS256"],
            audience=audience,
            leeway=30,
            options={
                "require": ["exp", "iat", "iss", "aud", "sub", "nonce", "email"],
                "verify_iss": False,
            },
        )
    except jwt.ExpiredSignatureError as exc:
        raise OAuthVerificationError("expired_token") from exc
    except jwt.InvalidAudienceError as exc:
        raise OAuthVerificationError("bad_audience") from exc
    except jwt.MissingRequiredClaimError as exc:
        if getattr(exc, "claim", "") == "nonce":
            raise OAuthVerificationError("bad_nonce") from exc
        raise OAuthVerificationError("bad_token") from exc
    except jwt.InvalidTokenError as exc:
        raise OAuthVerificationError("bad_token") from exc
    if not isinstance(claims, dict):
        raise OAuthVerificationError("bad_token")
    return claims


def _google_public_key(id_token: str, jwks: Any) -> Any:
    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise OAuthVerificationError("bad_token")
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.InvalidTokenError as exc:
        raise OAuthVerificationError("bad_token") from exc
    kid = header.get("kid")
    if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid:
        raise OAuthVerificationError("bad_token")
    match = next((key for key in jwks["keys"] if isinstance(key, dict) and key.get("kid") == kid), None)
    if match is None:
        raise OAuthVerificationError("bad_token")
    return PyJWK.from_dict(match).key


def _accepted_google_claims(claims: dict[str, Any], nonce: str) -> dict[str, Any]:
    issuer = claims.get("iss")
    canonical = canonical_issuer(GOOGLE_PROVIDER, issuer) if isinstance(issuer, str) else None
    if canonical is None:
        raise OAuthVerificationError("bad_issuer")
    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or token_nonce != nonce:
        raise OAuthVerificationError("bad_nonce")
    if claims.get("email_verified") is not True:
        raise OAuthVerificationError("unverified_email")
    email = claims.get("email")
    subject = claims.get("sub")
    if not isinstance(email, str) or not isinstance(subject, str) or not subject.strip():
        raise OAuthVerificationError("bad_token")
    normalized = normalize_email(email)
    if is_github_private_email(normalized) or "@" not in normalized:
        raise OAuthVerificationError("private_email")
    claims["iss"] = canonical
    claims["email"] = normalized
    return claims


def select_github_primary_email(payload: Any) -> str:
    """Return the single verified primary email, or raise."""
    if not isinstance(payload, list):
        raise OAuthVerificationError("unverified_email")
    primary = [
        item.get("email")
        for item in payload
        if isinstance(item, dict) and item.get("verified") is True and item.get("primary") is True
    ]
    if len(primary) != 1 or not isinstance(primary[0], str):
        raise OAuthVerificationError("unverified_email")
    email = normalize_email(primary[0])
    if is_github_private_email(email) or "@" not in email:
        raise OAuthVerificationError("private_email")
    return email


def _json_object(response: httpx.Response) -> dict[str, Any]:
    if response.status_code != 200:
        raise OAuthVerificationError("bad_token")
    try:
        body = response.json()
    except json.JSONDecodeError as exc:
        raise OAuthVerificationError("bad_token") from exc
    if not isinstance(body, dict):
        raise OAuthVerificationError("bad_token")
    return body
