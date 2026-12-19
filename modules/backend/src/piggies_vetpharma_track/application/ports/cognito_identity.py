"""Port for verifying a Cognito ID token before a tenant-choice ticket is issued."""

from __future__ import annotations

from typing import Protocol


class VerifiedCognitoIdentityView(Protocol):
    """Claims the login use case reads. The adapter owns JWKS and signature checks."""

    @property
    def issuer(self) -> str: ...

    @property
    def subject(self) -> str: ...

    @property
    def email(self) -> str: ...

    @property
    def profile_name(self) -> str | None: ...


class CognitoIdentityVerifier(Protocol):
    """Validate a Cognito ID token and return the claims used to bind an identity."""

    def verify(self, id_token: str) -> VerifiedCognitoIdentityView:
        """Return subject and email, or raise when the token is not acceptable."""
