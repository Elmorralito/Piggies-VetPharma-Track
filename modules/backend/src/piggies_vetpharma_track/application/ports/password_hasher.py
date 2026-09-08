"""Port for password hashing and verification."""

from __future__ import annotations

from typing import Protocol


class PasswordHasher(Protocol):
    """Hash and verify passwords without leaking algorithm details upward."""

    def hash(self, password: str) -> str:
        """Return a one-way password hash suitable for persistence."""

    def verify(self, password: str, password_hash: str) -> bool:
        """Return True when the plaintext matches the stored hash."""
