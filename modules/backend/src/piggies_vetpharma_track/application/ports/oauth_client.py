"""Ports for OAuth authorize URLs and code redemption. No HTTP here."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class OAuthClientConfig:
    """Non-secret view plus the secret the verifier needs. Callers must not log this object."""

    provider: str
    client_id: str
    client_secret: str
    redirect_uris: tuple[str, ...]
    issuer: str


@dataclass(frozen=True, slots=True)
class VerifiedExternalIdentity:
    """Identity proof that already passed issuer, audience, nonce, and email checks."""

    provider: str
    issuer: str
    subject: str
    email: str


@dataclass(frozen=True, slots=True)
class RedeemOAuthCodeCommand:
    """Authorization code plus the PKCE verifier and the nonce from the browser transaction."""

    provider: str
    code: str
    code_verifier: str
    redirect_uri: str
    nonce: str


class OAuthVerificationError(Exception):
    """Token exchange or ID-token checks failed. ``reason`` is a stable code, not a secret."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__("OAuth verification failed")


class OAuthIdentityVerifier(Protocol):
    """Exchange an authorization code and return a verified identity."""

    def redeem(self, command: RedeemOAuthCodeCommand) -> VerifiedExternalIdentity:
        """Redeem the code. Raise OAuthVerificationError on any failure."""


class AuthorizationUrlBuilder(Protocol):
    """Build a provider authorize URL. Must not embed the client secret."""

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
        """Return the browser redirect URL for the provider."""
