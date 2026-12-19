"""Argon2id password hashing adapter for the ``PasswordHasher`` port, backed by ``papita.auth``.

Behaviour is the framework's: Argon2id with argon2-cffi defaults, verification that never raises
on bad input, and a timing-equalising dummy verify for unknown or unusable hashes. Stored hashes
written by the previous pwdlib adapter verify unchanged (same ``$argon2id$`` encoding and
parameters); ``tests/auth/test_argon2_password_hasher_parity.py`` pins that.
"""

from __future__ import annotations

from papita.auth.passwords import Argon2PasswordHasher as _FrameworkArgon2PasswordHasher


class Argon2PasswordHasher(_FrameworkArgon2PasswordHasher):
    """Hash and verify passwords through ``papita.auth``; no app-specific overrides."""
