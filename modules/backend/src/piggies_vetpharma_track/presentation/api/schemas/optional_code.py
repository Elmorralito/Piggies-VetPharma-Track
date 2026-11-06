"""Shared request-field helpers for optional human codes."""

from __future__ import annotations

import secrets
from typing import Annotated

from pydantic import BeforeValidator, Field

_AUTO_CODE_LEN = 8


def generate_short_code() -> str:
    """Return an 8-character lowercase hexadecimal code."""
    return secrets.token_hex(_AUTO_CODE_LEN // 2)


def blank_to_short_code(value: object) -> str:
    """Treat missing/blank codes as auto-generated short hex codes."""
    if value is None:
        return generate_short_code()
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else generate_short_code()
    msg = "code must be a string or null"
    raise TypeError(msg)


# validate_default so omitted/blank defaults also become short codes.
OptionalCode32 = Annotated[
    str,
    BeforeValidator(blank_to_short_code),
    Field(min_length=1, max_length=32, validate_default=True),
]
OptionalCode64 = Annotated[
    str,
    BeforeValidator(blank_to_short_code),
    Field(min_length=1, max_length=64, validate_default=True),
]
OptionalCode128 = Annotated[
    str,
    BeforeValidator(blank_to_short_code),
    Field(min_length=1, max_length=128, validate_default=True),
]
