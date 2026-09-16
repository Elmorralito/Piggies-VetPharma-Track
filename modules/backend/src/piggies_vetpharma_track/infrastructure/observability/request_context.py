"""Request-scoped correlation and idempotency identifiers (NFR-7.1)."""

from __future__ import annotations

from contextvars import ContextVar
from uuid import UUID, uuid4

CORRELATION_HEADER = "X-Correlation-ID"
IDEMPOTENCY_HEADER = "Idempotency-Key"

_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
_idempotency_key: ContextVar[str | None] = ContextVar("idempotency_key", default=None)


def get_correlation_id() -> str | None:
    """Return the active correlation id, if any."""
    return _correlation_id.get()


def get_idempotency_key() -> str | None:
    """Return the active Idempotency-Key, if any."""
    return _idempotency_key.get()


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
        _correlation_id.set(correlation_id),
        _idempotency_key.set(idempotency_key),
    )


def reset_request_context(tokens: tuple[object, object]) -> None:
    """Restore previous contextvar values."""
    _correlation_id.reset(tokens[0])  # type: ignore[arg-type]
    _idempotency_key.reset(tokens[1])  # type: ignore[arg-type]


def ensure_correlation_id(raw: str | None) -> str:
    """Prefer a client-supplied correlation id; otherwise mint one."""
    if raw is not None and raw.strip():
        return raw.strip()
    return str(uuid4())
