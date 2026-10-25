"""Authentication and authorization domain errors (framework-agnostic)."""

from __future__ import annotations

from typing import Any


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


class ExternalLoginRejectedError(InvalidCredentialsError):
    """Social login failed closed.

    ``reason`` is a stable code for logs. It is never an email, authorization
    code, or token, and HTTP responses keep the generic credentials message.
    """

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__("Invalid credentials")


class ExternalLoginTenantRequiredError(AuthenticationError):
    """The provider account is not linked yet, so the first sign-in must name a tenant."""

    error_code = "TENANT_REQUIRED"

    def __init__(self, message: str = "Tenant slug is required") -> None:
        super().__init__(message)


class OAuthProviderDisabledError(AuthenticationError):
    """Provider is not configured, so the endpoint must not accept a login."""

    error_code = "OAUTH_PROVIDER_DISABLED"

    def __init__(self, message: str = "Sign-in provider is not available") -> None:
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


class AuthorizationError(Exception):
    """Caller is authenticated but not permitted for the requested scope."""

    error_code: str = "FORBIDDEN"

    def __init__(
        self,
        message: str = "Forbidden",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class LocationScopeError(Exception):
    """Location reference is missing, ambiguous, or not found in the tenant."""

    error_code: str = "LOCATION_SCOPE_INVALID"

    def __init__(
        self,
        message: str = "Location scope is invalid",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class UserNotFoundError(Exception):
    """Requested tenant user does not exist."""

    error_code: str = "USER_NOT_FOUND"

    def __init__(
        self,
        message: str = "User not found in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class DuplicateUserEmailError(Exception):
    """Email is already registered for another user in the tenant."""

    error_code: str = "DUPLICATE_USER_EMAIL"

    def __init__(
        self,
        message: str = "Email already exists in tenant",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)
