"""Unit tests for in-process and Redis-backed sliding-window rate limiting."""

from __future__ import annotations

from redis.exceptions import RedisError

from piggies_vetpharma_track.presentation.api.auth_rate_limit import (
    allow_ai_inference_attempt,
    allow_login_attempt,
    configure_redis_rate_limiter,
    reset_auth_rate_limits_for_tests,
)


class _BrokenRedis:
    """Minimal RedisClient stub that raises RedisError on every script call."""

    def evalsha(self, sha: str, numkeys: int, *keys_and_args: object) -> object:
        raise RedisError("redis down")

    def eval(self, script: str, numkeys: int, *keys_and_args: object) -> object:
        raise RedisError("redis down")

    def script_load(self, script: str) -> str:
        raise RedisError("redis down")


def test_ai_inference_budget_allows_then_blocks() -> None:
    reset_auth_rate_limits_for_tests()
    key = "ai:insights-triage:tenant:user:127.0.0.1"
    for _ in range(12):
        assert allow_ai_inference_attempt(key) is True
    assert allow_ai_inference_attempt(key) is False
    reset_auth_rate_limits_for_tests()
    assert allow_ai_inference_attempt(key) is True


def test_redis_rate_limiter_failure_policies() -> None:
    """Auth endpoints fail closed on Redis errors; AI inference fails open."""
    reset_auth_rate_limits_for_tests()
    configure_redis_rate_limiter("", client=_BrokenRedis())  # type: ignore[arg-type]
    try:
        assert allow_login_attempt("login:user@example.com:192.0.2.10") is False
        assert allow_ai_inference_attempt("ai:triage:tenant:user:192.0.2.10") is True
    finally:
        reset_auth_rate_limits_for_tests()
