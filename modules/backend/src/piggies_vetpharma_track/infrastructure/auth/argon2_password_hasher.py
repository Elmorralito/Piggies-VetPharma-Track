"""Argon2 password hashing adapter via pwdlib."""

from __future__ import annotations

from pwdlib import PasswordHash


class Argon2PasswordHasher:
    """Hash and verify passwords with Argon2 (default pwdlib recommended hasher)."""

    def __init__(self) -> None:
        self._hasher = PasswordHash.recommended()

    def hash(self, password: str) -> str:
        """Return an Argon2 hash of the plaintext password."""
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        """Return True when the plaintext matches the stored Argon2 hash."""
        try:
            return self._hasher.verify(password, password_hash)
        # Keep separate clauses: ruff on 3.14 may unparenthesize a joint except,
        # which breaks CI interrogate (Python 3.12 AST).
        except ValueError:
            return False
        except TypeError:
            return False
