"""In-process sliding-window throttle for credential / authorize endpoints.

Per-pod only (no shared store). Complements Cognito pool limits; fails closed on bursts.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_LOCK = threading.Lock()
_BUCKETS: dict[str, deque[float]] = defaultdict(deque)

# Conservative defaults: enough for MFA retries, tight against stuffing.
_LOGIN_LIMIT = 20
_LOGIN_WINDOW_SECONDS = 60.0
_AUTHORIZE_LIMIT = 30
_AUTHORIZE_WINDOW_SECONDS = 60.0
_ACCESS_REQUEST_LIMIT = 20
_ACCESS_REQUEST_WINDOW_SECONDS = 60.0
_COGNITO_EXCHANGE_LIMIT = 30
_COGNITO_EXCHANGE_WINDOW_SECONDS = 60.0
# Expensive inference (Insights / receipt / replenishment AI). Per user+tenant, per pod.
_AI_INFERENCE_LIMIT = 12
_AI_INFERENCE_WINDOW_SECONDS = 60.0


def _prune(bucket: deque[float], *, now: float, window: float) -> None:
    cutoff = now - window
    while bucket and bucket[0] < cutoff:
        bucket.popleft()


def allow_attempt(key: str, *, limit: int, window_seconds: float) -> bool:
    """Return True and record the attempt when under the limit."""
    now = time.monotonic()
    with _LOCK:
        bucket = _BUCKETS[key]
        _prune(bucket, now=now, window=window_seconds)
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def allow_login_attempt(key: str) -> bool:
    """Throttle password / MFA attempts (key should include normalized email)."""
    return allow_attempt(key, limit=_LOGIN_LIMIT, window_seconds=_LOGIN_WINDOW_SECONDS)


def allow_authorize_attempt(key: str) -> bool:
    """Throttle Hosted UI authorize URL minting."""
    return allow_attempt(key, limit=_AUTHORIZE_LIMIT, window_seconds=_AUTHORIZE_WINDOW_SECONDS)


def allow_access_request_attempt(key: str) -> bool:
    """Throttle tenant access-request create attempts (including probes)."""
    return allow_attempt(
        key,
        limit=_ACCESS_REQUEST_LIMIT,
        window_seconds=_ACCESS_REQUEST_WINDOW_SECONDS,
    )


def allow_cognito_exchange_attempt(key: str) -> bool:
    """Throttle Cognito code/token exchange."""
    return allow_attempt(
        key,
        limit=_COGNITO_EXCHANGE_LIMIT,
        window_seconds=_COGNITO_EXCHANGE_WINDOW_SECONDS,
    )


def allow_ai_inference_attempt(key: str) -> bool:
    """Throttle user-triggered AI inference (triage, deep analysis, receipt/replenishment assists)."""
    return allow_attempt(
        key,
        limit=_AI_INFERENCE_LIMIT,
        window_seconds=_AI_INFERENCE_WINDOW_SECONDS,
    )


def reset_auth_rate_limits_for_tests() -> None:
    """Clear buckets between unit tests."""
    with _LOCK:
        _BUCKETS.clear()
