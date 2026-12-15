"""Request-scoped correlation and idempotency identifiers (NFR-7.1).

The values live in the framework's context variables (``papita.core.context``), which
``papita.web``'s correlation middleware binds for every request. Reading and writing them here
keeps one source of truth, so log lines, the outbox writer and the idempotency gate see the same ids
as the response header.
"""

from __future__ import annotations

from uuid import UUID

from papita.core import context as platform_context

CORRELATION_HEADER = "X-Correlation-ID"
IDEMPOTENCY_HEADER = "Idempotency-Key"


def get_correlation_id() -> str | None:
    """Return the active correlation id, if any."""
    return platform_context.correlation_id_var.get()


def get_idempotency_key() -> str | None:
    """Return the active Idempotency-Key, if any."""
    return platform_context.idempotency_key_var.get()


def get_correlation_uuid() -> UUID | None:
    """Parse the active correlation id as a UUID when well-formed."""
    raw = get_correlation_id()
    if raw is None:
        return None
    try:
        return UUID(raw)
    except ValueError:
        return None


def set_request_context(
    *,
    correlation_id: str | None,
    idempotency_key: str | None,
) -> tuple[object, object]:
    """Bind identifiers for the current task; return tokens for reset."""
    return (
        platform_context.correlation_id_var.set(correlation_id),
        platform_context.idempotency_key_var.set(idempotency_key),
    )


def reset_request_context(tokens: tuple[object, object]) -> None:
    """Restore previous contextvar values."""
    platform_context.correlation_id_var.reset(tokens[0])  # type: ignore[arg-type]
    platform_context.idempotency_key_var.reset(tokens[1])  # type: ignore[arg-type]
