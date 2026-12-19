"""Parity checks for the papita.auth adoption: stored credentials keep working across the swap.

Password hashes persisted by the previous pwdlib adapter must verify under the papita.auth
facade so a deploy never locks anyone out. Personal API tokens keep their ``vpt_`` format
and SHA-256 storage; the domain module is not changed because the domain layer may not
import ``papita.auth``.
"""

from __future__ import annotations

from papita.auth import api_tokens as framework_api_tokens

from piggies_vetpharma_track.domain.identity.api_access_token import (
    TOKEN_PREFIX,
    api_token_hash_matches,
    hash_api_access_token,
    is_api_access_token,
    mint_api_access_token,
)
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher

_PASSWORD = "-".join(["parity", "check", "password", "2026"])
# Argon2id hash produced by pwdlib.PasswordHash.recommended().hash(_PASSWORD) before pwdlib removal.
_LEGACY_PWDLIB_HASH = "$".join(
    [
        "",
        "argon2id",
        "v=19",
        "m=65536,t=3,p=4",
        "9oaGCPWRCuxKtlXb9aA+cQ",
        "4GyOuY6pJ4CbZoRk+6qHqMSxDc3PApilum3WohSgpLQ",
    ]
)


def test_legacy_pwdlib_hash_verifies_under_papita_facade() -> None:
    facade = Argon2PasswordHasher()

    assert facade.verify(_PASSWORD, _LEGACY_PWDLIB_HASH) is True
    assert facade.verify(_PASSWORD + "x", _LEGACY_PWDLIB_HASH) is False


def test_papita_facade_hash_round_trips() -> None:
    facade = Argon2PasswordHasher()
    facade_hash = facade.hash(_PASSWORD)

    assert facade_hash.startswith("$argon2id$")
    assert facade.verify(_PASSWORD, facade_hash) is True
    assert facade.verify(_PASSWORD + "x", facade_hash) is False


def test_facade_verify_is_false_for_unusable_hashes() -> None:
    facade = Argon2PasswordHasher()

    assert facade.verify(_PASSWORD, "not-a-hash") is False
    assert facade.verify(_PASSWORD, None) is False  # type: ignore[arg-type]


def test_api_token_hash_matches_framework_digest() -> None:
    plaintext, visible_prefix, stored_hash = mint_api_access_token()

    assert stored_hash == framework_api_tokens.hash_token(plaintext)
    assert visible_prefix == framework_api_tokens.visible_prefix(plaintext)
    assert api_token_hash_matches(stored_hash, hash_api_access_token(plaintext)) is True


def test_framework_generated_token_is_recognised_as_personal_token() -> None:
    generated = framework_api_tokens.generate(TOKEN_PREFIX)

    assert is_api_access_token(generated.plaintext) is True
    assert generated.token_hash == hash_api_access_token(generated.plaintext)
