"""Isolated Settings builders for API tests (ignore developer .env Redis)."""

from __future__ import annotations

from typing import Any

from piggies_vetpharma_track.infrastructure.config.settings import Settings


def isolated_auth_settings(**overrides: Any) -> Settings:
    """JWT-only test settings: blank Redis and never require it.

    ``Settings.model_validate`` still reads env for omitted keys, so callers must
    force ``redis_url`` / ``session_require_redis`` or a local ``.env`` can attach
    tests to a live store (or fail closed when ``SESSION_REQUIRE_REDIS`` is set).
    """
    payload: dict[str, Any] = {
        "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
        "jwt_issuer": "piggies-vetpharma-track-test",
        "jwt_expire_minutes": 30,
        "redis_url": "",
        "session_require_redis": False,
    }
    payload.update(overrides)
    return Settings(_env_file=None, **payload)
