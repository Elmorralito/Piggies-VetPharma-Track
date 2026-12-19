"""Sliding-window throttle for credential, authorize, and AI inference endpoints.

Uses ``papita.redis.rate_limit.SlidingWindowRateLimiter`` when ``REDIS_URL`` is configured
(one atomic Lua call per hit, shared across replicas). Falls back to an in-process sliding
window when Redis is not configured (local dev and unit tests).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from papita.redis import FailurePolicy, KeyBuilder, RedisClient, SlidingWindowRateLimiter
from redis import Redis

_LOCK = threading.Lock()
_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_REDIS_LIMITERS: dict[str, SlidingWindowRateLimiter] = {}

# Conservative defaults: enough for MFA retries, tight against stuffing.
_LOGIN_LIMIT = 20
_LOGIN_WINDOW_SECONDS = 60
_AUTHORIZE_LIMIT = 30
_AUTHORIZE_WINDOW_SECONDS = 60
_ACCESS_REQUEST_LIMIT = 20
_ACCESS_REQUEST_WINDOW_SECONDS = 60
_COGNITO_EXCHANGE_LIMIT = 30
_COGNITO_EXCHANGE_WINDOW_SECONDS = 60
# Expensive inference (Insights / receipt / replenishment AI). Per user+tenant.
_AI_INFERENCE_LIMIT = 12
_AI_INFERENCE_WINDOW_SECONDS = 60

_APP_NAME = "vetpharma"


def configure_redis_rate_limiter(
    redis_url: str,
    *,
    environment: str = "dev",
    client: RedisClient | None = None,
) -> None:
    """Enable Redis-backed shared rate limits when ``redis_url`` or ``client`` is provided.

    Pass an empty ``redis_url`` (and ``client=None``) to fall back to in-process buckets.
    Auth endpoints use ``FailurePolicy.CLOSED``; AI inference uses ``FailurePolicy.OPEN``.
    """
    resolved: RedisClient | None = client
    if resolved is None:
        cleaned = redis_url.strip()
        if not cleaned:
            with _LOCK:
                _REDIS_LIMITERS.clear()
            return
        resolved = Redis.from_url(cleaned, socket_connect_timeout=1.0, socket_timeout=1.0)

    keys = KeyBuilder(_APP_NAME, environment or "dev")
    limiters = {
        "login": SlidingWindowRateLimiter(
            resolved,
            keys,
            limit=_LOGIN_LIMIT,
            window_seconds=_LOGIN_WINDOW_SECONDS,
            failure_policy=FailurePolicy.CLOSED,
            name="login",
        ),
        "authorize": SlidingWindowRateLimiter(
            resolved,
            keys,
            limit=_AUTHORIZE_LIMIT,
            window_seconds=_AUTHORIZE_WINDOW_SECONDS,
            failure_policy=FailurePolicy.CLOSED,
            name="authorize",
        ),
        "access_request": SlidingWindowRateLimiter(
            resolved,
            keys,
            limit=_ACCESS_REQUEST_LIMIT,
            window_seconds=_ACCESS_REQUEST_WINDOW_SECONDS,
            failure_policy=FailurePolicy.CLOSED,
            name="access_request",
        ),
        "cognito_exchange": SlidingWindowRateLimiter(
            resolved,
            keys,
            limit=_COGNITO_EXCHANGE_LIMIT,
            window_seconds=_COGNITO_EXCHANGE_WINDOW_SECONDS,
            failure_policy=FailurePolicy.CLOSED,
            name="cognito_exchange",
        ),
        "ai_inference": SlidingWindowRateLimiter(
            resolved,
            keys,
            limit=_AI_INFERENCE_LIMIT,
            window_seconds=_AI_INFERENCE_WINDOW_SECONDS,
            failure_policy=FailurePolicy.OPEN,
            name="ai_inference",
        ),
    }
    with _LOCK:
        _REDIS_LIMITERS.clear()
        _REDIS_LIMITERS.update(limiters)


def _prune(bucket: deque[float], *, now: float, window: float) -> None:
    cutoff = now - window
    while bucket and bucket[0] < cutoff:
        bucket.popleft()


def allow_attempt(key: str, *, limit: int, window_seconds: float) -> bool:
    """Return True and record the attempt in-process when under the limit."""
    now = time.monotonic()
    with _LOCK:
        bucket = _BUCKETS[key]
        _prune(bucket, now=now, window=window_seconds)
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def _check(name: str, key: str, *, limit: int, window_seconds: float) -> bool:
    limiter = _REDIS_LIMITERS.get(name)
    if limiter is not None:
        return limiter.hit(key).allowed
    return allow_attempt(key, limit=limit, window_seconds=window_seconds)


def allow_login_attempt(key: str) -> bool:
    """Throttle password / MFA attempts (key should include normalized email)."""
    return _check("login", key, limit=_LOGIN_LIMIT, window_seconds=_LOGIN_WINDOW_SECONDS)


def allow_authorize_attempt(key: str) -> bool:
    """Throttle Hosted UI authorize URL minting."""
    return _check("authorize", key, limit=_AUTHORIZE_LIMIT, window_seconds=_AUTHORIZE_WINDOW_SECONDS)


def allow_access_request_attempt(key: str) -> bool:
    """Throttle tenant access-request create attempts (including probes)."""
    return _check(
        "access_request",
        key,
        limit=_ACCESS_REQUEST_LIMIT,
        window_seconds=_ACCESS_REQUEST_WINDOW_SECONDS,
    )


def allow_cognito_exchange_attempt(key: str) -> bool:
    """Throttle Cognito code/token exchange."""
    return _check(
        "cognito_exchange",
        key,
        limit=_COGNITO_EXCHANGE_LIMIT,
        window_seconds=_COGNITO_EXCHANGE_WINDOW_SECONDS,
    )


def allow_ai_inference_attempt(key: str) -> bool:
    """Throttle user-triggered AI inference (triage, deep analysis, receipt/replenishment assists)."""
    return _check(
        "ai_inference",
        key,
        limit=_AI_INFERENCE_LIMIT,
        window_seconds=_AI_INFERENCE_WINDOW_SECONDS,
    )


def reset_auth_rate_limits_for_tests() -> None:
    """Clear in-process buckets and detach any Redis limiter between unit tests."""
    with _LOCK:
        _BUCKETS.clear()
        _REDIS_LIMITERS.clear()
