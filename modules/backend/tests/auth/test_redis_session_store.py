"""Unit tests for Redis sliding idle sessions (no Docker)."""

from __future__ import annotations

from uuid import uuid4

import pytest

redis = pytest.importorskip("redis")

from piggies_vetpharma_track.infrastructure.cache.redis_session_store import (  # noqa: E402
    NullSessionStore,
    RedisSessionStore,
)


@pytest.fixture
def redis_client():
    try:
        client = redis.Redis(host="127.0.0.1", port=6379, db=15, decode_responses=False)
        client.ping()
    except Exception:  # noqa: BLE001
        pytest.skip("Redis not available on 127.0.0.1:6379")
    client.flushdb()
    yield client
    client.flushdb()


def test_null_store_always_allows_touch() -> None:
    store = NullSessionStore()
    assert store.touch(tenant_id=uuid4(), user_id=uuid4(), jti=uuid4(), idle_seconds=60) is True
    assert store.is_enforcing() is False
    assert store.ping() is True
    assert store.get_membership_gate(tenant_id=uuid4(), user_id=uuid4()) is None


def test_create_touch_and_idle_expiry(redis_client) -> None:
    store = RedisSessionStore(redis_client, touch_min_interval_seconds=5)
    tenant_id = uuid4()
    user_id = uuid4()
    jti = uuid4()
    store.create(
        tenant_id=tenant_id,
        user_id=user_id,
        jti=jti,
        idle_seconds=120,
        absolute_seconds=600,
        max_concurrent=5,
    )
    assert store.touch(tenant_id=tenant_id, user_id=user_id, jti=jti, idle_seconds=120) is True
    redis_client.delete(f"sess:{tenant_id}:{jti}")
    assert store.touch(tenant_id=tenant_id, user_id=user_id, jti=jti, idle_seconds=120) is False


def test_revoke_blocks_touch(redis_client) -> None:
    store = RedisSessionStore(redis_client, touch_min_interval_seconds=5)
    tenant_id = uuid4()
    user_id = uuid4()
    jti = uuid4()
    store.create(
        tenant_id=tenant_id,
        user_id=user_id,
        jti=jti,
        idle_seconds=120,
        absolute_seconds=600,
        max_concurrent=5,
    )
    store.revoke_user(tenant_id=tenant_id, user_id=user_id, absolute_seconds=600)
    assert store.touch(tenant_id=tenant_id, user_id=user_id, jti=jti, idle_seconds=120) is False


def test_max_concurrent_evicts_oldest(redis_client) -> None:
    store = RedisSessionStore(redis_client, touch_min_interval_seconds=5)
    tenant_id = uuid4()
    user_id = uuid4()
    jtis = [uuid4() for _ in range(3)]
    for jti in jtis:
        store.create(
            tenant_id=tenant_id,
            user_id=user_id,
            jti=jti,
            idle_seconds=120,
            absolute_seconds=600,
            max_concurrent=2,
        )
    # Oldest should be gone
    assert store.touch(tenant_id=tenant_id, user_id=user_id, jti=jtis[0], idle_seconds=120) is False
    assert store.touch(tenant_id=tenant_id, user_id=user_id, jti=jtis[1], idle_seconds=120) is True
    assert store.touch(tenant_id=tenant_id, user_id=user_id, jti=jtis[2], idle_seconds=120) is True


def test_membership_gate_cache_roundtrip(redis_client) -> None:
    from piggies_vetpharma_track.application.ports.membership_status import MembershipGate

    store = RedisSessionStore(redis_client, touch_min_interval_seconds=5)
    tenant_id = uuid4()
    user_id = uuid4()
    gate = MembershipGate(is_active=True, session_idle_timeout_minutes=20)
    store.put_membership_gate(tenant_id=tenant_id, user_id=user_id, gate=gate, ttl_seconds=60)
    assert store.get_membership_gate(tenant_id=tenant_id, user_id=user_id) == gate
    store.invalidate_membership_gate(tenant_id=tenant_id, user_id=user_id)
    assert store.get_membership_gate(tenant_id=tenant_id, user_id=user_id) is None
    assert store.is_enforcing() is True
    assert store.ping() is True
