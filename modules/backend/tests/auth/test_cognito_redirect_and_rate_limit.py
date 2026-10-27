"""Cognito redirect allowlist + in-process auth rate limits."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from piggies_vetpharma_track.infrastructure.config.settings import (
    Settings,
    assert_cognito_redirect_uri,
)
from piggies_vetpharma_track.presentation.api.auth_rate_limit import (
    allow_login_attempt,
    reset_auth_rate_limits_for_tests,
)

_JWT = "x" * 32


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "jwt_secret_key": _JWT,
        "cognito_issuer_url": "https://cognito-idp.us-east-2.amazonaws.com/us-east-2_test",
        "cognito_app_client_id": "test-client",
    }
    base.update(overrides)
    return Settings.model_validate(base)


def test_assert_cognito_redirect_accepts_exact_callback() -> None:
    settings = _settings()
    assert_cognito_redirect_uri(settings, "https://piggies.example/api/auth/cognito/callback")


def test_assert_cognito_redirect_rejects_wrong_path() -> None:
    settings = _settings()
    with pytest.raises(ValueError, match="path must be"):
        assert_cognito_redirect_uri(settings, "https://piggies.example/callback")


def test_assert_cognito_redirect_enforces_allowlist() -> None:
    settings = _settings(
        cognito_oauth_redirect_uris="https://piggies.example/api/auth/cognito/callback",
    )
    assert_cognito_redirect_uri(settings, "https://piggies.example/api/auth/cognito/callback")
    with pytest.raises(ValueError, match="allowlist"):
        assert_cognito_redirect_uri(settings, "https://evil.example/api/auth/cognito/callback")


def test_settings_reject_bad_cognito_allowlist_entry() -> None:
    with pytest.raises(ValidationError):
        _settings(cognito_oauth_redirect_uris="https://evil.example/wrong")


def test_login_rate_limit_trips() -> None:
    reset_auth_rate_limits_for_tests()
    key = "login:user@example.com:127.0.0.1"
    assert all(allow_login_attempt(key) for _ in range(20))
    assert allow_login_attempt(key) is False
    reset_auth_rate_limits_for_tests()
