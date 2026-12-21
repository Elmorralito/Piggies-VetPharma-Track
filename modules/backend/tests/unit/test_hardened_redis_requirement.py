"""Hardened environments must share rate-limit state through Redis (fail closed at boot)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from piggies_vetpharma_track.infrastructure.config.settings import Settings

_HOSTS = '["api.example.internal","127.0.0.1"]'


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "jwt_secret_key": "-".join(["test", "jwt", "secret", "key", "minimum", "thirty", "two", "chars"]),
        "jwt_issuer": "piggies-vetpharma-track-test",
        "jwt_expire_minutes": 30,
    }
    values.update(overrides)
    return Settings.model_validate(values)


@pytest.mark.parametrize("environment", ["preprod", "prod"])
def test_hardened_environment_refuses_boot_without_redis(environment: str) -> None:
    with pytest.raises(ValidationError, match="REDIS_URL is required"):
        _settings(environment=environment, allowed_hosts=_HOSTS, redis_url="")


@pytest.mark.parametrize("environment", ["preprod", "prod"])
def test_hardened_environment_boots_with_redis(environment: str) -> None:
    settings = _settings(
        environment=environment,
        allowed_hosts=_HOSTS,
        redis_url="redis://127.0.0.1:6379/0",
    )
    assert settings.redis_url.startswith("redis://")


@pytest.mark.parametrize("environment", ["local", "ci"])
def test_local_and_ci_keep_in_process_fallback(environment: str) -> None:
    settings = _settings(environment=environment, redis_url="")
    assert settings.redis_url == ""
