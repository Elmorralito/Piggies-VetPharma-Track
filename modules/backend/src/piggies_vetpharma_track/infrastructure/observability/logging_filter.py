"""Secret-safe logging helpers with correlation fields (NFR-4.4 / NFR-7.1 / NFR-7.2)."""

from __future__ import annotations

import logging
import re

from papita.core.logging import configure_logging
from papita.core.settings import PlatformSettings

from piggies_vetpharma_track.infrastructure.observability.request_context import (
    get_correlation_id,
    get_idempotency_key,
)

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(jwt[_-]?secret[_-]?key\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(password\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(authorization:\s*bearer\s+)(\S+)", re.IGNORECASE),
    re.compile(r"(\bvpt_)[A-Za-z0-9_-]{16,}"),
    re.compile(r"(client[_-]?secret\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(code_verifier\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(id_token\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(access_token\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(selection_token\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(\bnonce\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(\bcode\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(kev[_-]?api[_-]?key\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(finsentqwen[_-]?api[_-]?key\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(postgresql(?:\+\w+)?://[^:\s]+):([^@\s]+)@", re.IGNORECASE),
)


def redact_secrets(message: str) -> str:
    """Mask credential-like substrings before they reach log sinks."""
    redacted = message
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 2 and "postgresql" in pattern.pattern.lower():
            redacted = pattern.sub(r"\1:***@", redacted)
        else:
            redacted = pattern.sub(r"\1***", redacted)
    return redacted


class SecretRedactingFilter(logging.Filter):
    """Logging filter that redacts secrets from record messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        """function filter."""
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    key: redact_secrets(value) if isinstance(value, str) else value
                    for key, value in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(redact_secrets(arg) if isinstance(arg, str) else arg for arg in record.args)
        return True


class CorrelationContextFilter(logging.Filter):
    """Attach correlation / idempotency ids onto every log record (NFR-7.1)."""

    def filter(self, record: logging.LogRecord) -> bool:
        """function filter."""
        if not hasattr(record, "correlation_id"):
            record.correlation_id = get_correlation_id()
        if not hasattr(record, "idempotency_key"):
            record.idempotency_key = get_idempotency_key()
        return True


def _attach_app_filters(handler: logging.Handler) -> None:
    """Add the app's redaction and correlation filters to ``handler`` once."""
    if not any(isinstance(existing, SecretRedactingFilter) for existing in handler.filters):
        handler.addFilter(SecretRedactingFilter())
    if not any(isinstance(existing, CorrelationContextFilter) for existing in handler.filters):
        handler.addFilter(CorrelationContextFilter())


def configure_service_logging(settings: PlatformSettings) -> None:
    """Configure process logging through the framework, keeping this app's secret and correlation filters.

    ``configure_logging`` replaces the root handlers, so the app filters are attached to those handlers
    rather than to the root logger: handler filters also see records propagated from child loggers.
    Safe to call more than once; each call replaces the handlers and re-attaches the filters.
    """
    configure_logging(
        service=settings.service_name,
        environment=settings.environment,
        level=settings.log_level,
        json_output=settings.log_json,
    )
    for handler in logging.getLogger().handlers:
        _attach_app_filters(handler)
