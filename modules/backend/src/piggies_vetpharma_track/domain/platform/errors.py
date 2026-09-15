"""Platform domain errors (idempotency / outbox)."""

from __future__ import annotations

from typing import Any


class PlatformDomainError(Exception):
    """Base for platform invariant violations."""

    error_code = "PLATFORM_DOMAIN_ERROR"

    def __init__(
        self,
        message: str = "Platform domain error",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class IdempotencyKeyMissingError(PlatformDomainError):
    """State-changing request lacked the required Idempotency-Key header."""

    error_code = "IDEMPOTENCY_KEY_REQUIRED"

    def __init__(
        self,
        message: str = "Idempotency-Key header is required for state-changing requests",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class IdempotencyKeyConflictError(PlatformDomainError):
    """Same Idempotency-Key reused with a different payload."""

    error_code = "IDEMPOTENCY_KEY_CONFLICT"

    def __init__(
        self,
        message: str = "Idempotency-Key was already used with a different payload",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)


class InvalidCursorError(PlatformDomainError):
    """Opaque pagination cursor is malformed or does not match the listing."""

    error_code = "INVALID_CURSOR"

    def __init__(
        self,
        message: str = "Pagination cursor is invalid",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
