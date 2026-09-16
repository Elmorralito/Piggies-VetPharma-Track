"""Secret-safe logging helpers (NFR-4.4)."""

from __future__ import annotations

import logging
import re

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(jwt[_-]?secret[_-]?key\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(password\s*[=:]\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(authorization:\s*bearer\s+)(\S+)", re.IGNORECASE),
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


def install_secret_redacting_filter(logger: logging.Logger | None = None) -> None:
    """Attach :class:`SecretRedactingFilter` to ``logger`` (root by default)."""
    target = logger if logger is not None else logging.getLogger()
    for existing in target.filters:
        if isinstance(existing, SecretRedactingFilter):
            return
    target.addFilter(SecretRedactingFilter())
