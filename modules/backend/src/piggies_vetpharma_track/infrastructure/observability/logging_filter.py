"""Secret-safe logging helpers with correlation fields (NFR-4.4 / NFR-7.1 / NFR-7.2)."""

from __future__ import annotations

import logging
import re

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


def install_secret_redacting_filter(logger: logging.Logger | None = None) -> None:
    """Attach :class:`SecretRedactingFilter` to ``logger`` (root by default)."""
    target = logger if logger is not None else logging.getLogger()
    for existing in target.filters:
        if isinstance(existing, SecretRedactingFilter):
            return
    target.addFilter(SecretRedactingFilter())


def install_observability_logging_filters(logger: logging.Logger | None = None) -> None:
    """Install secret redaction + correlation context filters once."""
    target = logger if logger is not None else logging.getLogger()
    install_secret_redacting_filter(target)
    for existing in target.filters:
        if isinstance(existing, CorrelationContextFilter):
            return
    target.addFilter(CorrelationContextFilter())
