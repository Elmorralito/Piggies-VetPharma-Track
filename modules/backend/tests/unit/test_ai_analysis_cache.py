"""Unit tests for AI analysis cache adapters and secret log redaction."""

from __future__ import annotations

from piggies_vetpharma_track.infrastructure.cache.ai_analysis_cache import (
    InMemoryTtlAiCache,
    NullAiCache,
    build_ai_cache,
)
from piggies_vetpharma_track.infrastructure.observability.logging_filter import redact_secrets


def test_in_memory_ttl_cache_lru_and_single_flight() -> None:
    cache = InMemoryTtlAiCache(maxsize=2)
    cache.set_json("k1", '{"a":1}', ttl_seconds=60)
    cache.set_json("k2", '{"a":2}', ttl_seconds=60)
    assert cache.get_json("k1") == '{"a":1}'
    # k2 is now LRU and gets evicted when k3 arrives
    cache.set_json("k3", '{"a":3}', ttl_seconds=60)
    assert cache.get_json("k2") is None
    assert cache.get_json("k1") == '{"a":1}'
    assert cache.get_json("k3") == '{"a":3}'

    assert cache.acquire_flight("f1", ttl_seconds=10) is True
    assert cache.acquire_flight("f1", ttl_seconds=10) is False
    cache.release_flight("f1")
    assert cache.acquire_flight("f1", ttl_seconds=10) is True


def test_build_ai_cache_defaults_to_in_memory_when_redis_url_blank() -> None:
    cache = build_ai_cache("")
    assert isinstance(cache, InMemoryTtlAiCache)
    null = NullAiCache()
    null.set_json("k", "{}", ttl_seconds=60)
    assert null.get_json("k") is None


def test_logging_filter_redacts_barely_ai_keys() -> None:
    msg = "config kev_api_key=supersecret123 finsentqwen_api_key:anothersecret456"
    redacted = redact_secrets(msg)
    assert "supersecret123" not in redacted
    assert "anothersecret456" not in redacted
    assert "kev_api_key=***" in redacted
    assert "finsentqwen_api_key:***" in redacted
