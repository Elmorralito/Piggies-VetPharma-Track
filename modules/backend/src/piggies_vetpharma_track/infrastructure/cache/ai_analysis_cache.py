"""AI analysis cache adapters: Redis when configured, bounded in-memory LRU fallback otherwise."""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict

from redis import Redis
from redis.exceptions import RedisError

from piggies_vetpharma_track.application.ports.ai_cache import AiAnalysisCachePort

logger = logging.getLogger(__name__)

_FLIGHT_PREFIX = "ai_flight:"


class NullAiCache:
    """No-op cache for tests or explicitly uncached runs."""

    def get_json(self, key: str) -> str | None:  # pylint: disable=useless-return
        """Always miss."""
        del key
        return None

    def set_json(self, key: str, payload: str, *, ttl_seconds: int) -> None:
        """Ignore writes."""
        del key, payload, ttl_seconds

    def acquire_flight(self, key: str, *, ttl_seconds: int) -> bool:
        """Always allow execution."""
        del key, ttl_seconds
        return True

    def release_flight(self, key: str) -> None:
        """No-op release."""
        del key


class InMemoryTtlAiCache:
    """Thread-safe bounded LRU + TTL cache for single-process dev/CI when REDIS_URL is blank."""

    def __init__(self, *, maxsize: int = 256) -> None:
        if maxsize < 1:
            msg = "maxsize must be >= 1"
            raise ValueError(msg)
        self._maxsize = maxsize
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._flights: dict[str, float] = {}

    def get_json(self, key: str) -> str | None:
        """Return cached JSON if present and unexpired."""
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires_at, payload = entry
            if expires_at <= now:
                self._entries.pop(key, None)
                return None
            self._entries.move_to_end(key)
            return payload

    def set_json(self, key: str, payload: str, *, ttl_seconds: int) -> None:
        """Insert or refresh ``key`` with a monotonic TTL, evicting oldest if full."""
        if ttl_seconds <= 0:
            return
        expires_at = time.monotonic() + ttl_seconds
        with self._lock:
            self._entries[key] = (expires_at, payload)
            self._entries.move_to_end(key)
            while len(self._entries) > self._maxsize:
                self._entries.popitem(last=False)

    def acquire_flight(self, key: str, *, ttl_seconds: int) -> bool:
        """Acquire a process-local single-flight marker until ``ttl_seconds`` expires."""
        now = time.monotonic()
        with self._lock:
            deadline = self._flights.get(key)
            if deadline is not None and deadline > now:
                return False
            self._flights[key] = now + max(1, ttl_seconds)
            return True

    def release_flight(self, key: str) -> None:
        """Release the process-local single-flight marker."""
        with self._lock:
            self._flights.pop(key, None)


class RedisAiCache:
    """Redis-backed AI analysis cache with fail-open reads/writes so outages never break callers."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    def get_json(self, key: str) -> str | None:
        """Fetch cached JSON string from Redis, returning ``None`` on miss or Redis error."""
        try:
            raw = self._client.get(key)
        except RedisError as exc:
            logger.warning("Redis AI cache get failed for %s: %s", key, exc)
            return None
        if raw is None:
            return None
        if isinstance(raw, bytes):
            return raw.decode("utf-8")
        return str(raw)

    def set_json(self, key: str, payload: str, *, ttl_seconds: int) -> None:
        """Store JSON string in Redis with ``EX`` TTL."""
        if ttl_seconds <= 0:
            return
        try:
            self._client.set(key, payload, ex=ttl_seconds)
        except RedisError as exc:
            logger.warning("Redis AI cache set failed for %s: %s", key, exc)

    def acquire_flight(self, key: str, *, ttl_seconds: int) -> bool:
        """Use atomic ``SET NX EX`` for cross-worker single-flight deduplication."""
        try:
            acquired = self._client.set(f"{_FLIGHT_PREFIX}{key}", "1", nx=True, ex=max(1, ttl_seconds))
        except RedisError as exc:
            logger.warning("Redis AI flight lock failed for %s: %s", key, exc)
            return True
        return bool(acquired)

    def release_flight(self, key: str) -> None:
        """Delete the Redis single-flight key."""
        try:
            self._client.delete(f"{_FLIGHT_PREFIX}{key}")
        except RedisError as exc:
            logger.warning("Redis AI flight release failed for %s: %s", key, exc)


def build_ai_cache(redis_url: str) -> AiAnalysisCachePort:
    """Build ``RedisAiCache`` when ``redis_url`` is configured, else ``InMemoryTtlAiCache``."""
    cleaned = redis_url.strip()
    if not cleaned:
        return InMemoryTtlAiCache(maxsize=256)
    client = Redis.from_url(cleaned, socket_connect_timeout=1.5, socket_timeout=1.5)
    return RedisAiCache(client)
