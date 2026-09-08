"""Authentication domain errors (framework-agnostic)."""

from __future__ import annotations


class AuthenticationError(Exception):
    """Base class for authentication failures."""

    error_code: str = "AUTHENTICATION_FAILED"

    def __init__(self, message: str = "Authentication failed") -> None:
        self.message = message
        super().__init__(message)


class InvalidCredentialsError(AuthenticationError):
    """Email/password (or tenant) combination is not valid."""

    error_code = "INVALID_CREDENTIALS"

    def __init__(self, message: str = "Invalid credentials") -> None:
        super().__init__(message)


class InvalidTokenError(AuthenticationError):
    """Token is missing, malformed, or has an invalid signature/claims."""

    error_code = "INVALID_TOKEN"

    def __init__(self, message: str = "Invalid access token") -> None:
        super().__init__(message)


class TokenExpiredError(AuthenticationError):
    """Token signature is valid but the expiry window has passed."""

    error_code = "TOKEN_EXPIRED"

    def __init__(self, message: str = "Access token has expired") -> None:
        super().__init__(message)
