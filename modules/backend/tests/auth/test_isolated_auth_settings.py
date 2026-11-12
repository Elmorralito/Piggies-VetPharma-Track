"""API test Settings must not inherit a developer .env Redis requirement."""

from __future__ import annotations

import pytest

from support.auth_settings import isolated_auth_settings


def test_isolated_auth_settings_blanks_redis_even_when_env_requires_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.setenv("SESSION_REQUIRE_REDIS", "true")
    settings = isolated_auth_settings()
    assert settings.redis_url == ""
    assert settings.session_require_redis is False
