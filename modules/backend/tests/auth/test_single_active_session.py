"""Tests for single-active-session enforcement and Redis session tracking."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.membership_status import MembershipGate
from piggies_vetpharma_track.application.use_cases.resolve_auth_context import (
    ResolveAuthContextHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import InvalidTokenError
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import ValidatedAccessToken
from piggies_vetpharma_track.infrastructure.cache.redis_session_store import RedisSessionStore
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings, get_session_store
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers
from support.password_session import access_token


class _InMemoryEnforcingSessionStore:
    """In-memory SessionStore fake enforcing FIFO max_concurrent eviction."""

    def __init__(self) -> None:
        self._sessions: dict[tuple[uuid.UUID, uuid.UUID], list[uuid.UUID]] = {}
        self._revoked: set[tuple[uuid.UUID, uuid.UUID]] = set()
        self._gates: dict[tuple[uuid.UUID, uuid.UUID], MembershipGate] = {}
        self.create_max_concurrents: list[int] = []

    def create(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        jti: uuid.UUID,
        idle_seconds: int,
        absolute_seconds: int,
        max_concurrent: int,
    ) -> None:
        _ = idle_seconds, absolute_seconds
        self.create_max_concurrents.append(max_concurrent)
        key = (tenant_id, user_id)
        self._revoked.discard(key)
        bucket = self._sessions.setdefault(key, [])
        bucket.append(jti)
        while len(bucket) > max_concurrent:
            bucket.pop(0)

    def touch(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        jti: uuid.UUID,
        idle_seconds: int,
    ) -> bool:
        _ = idle_seconds
        key = (tenant_id, user_id)
        if key in self._revoked:
            return False
        return jti in self._sessions.get(key, ())

    def revoke_session(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        jti: uuid.UUID,
    ) -> None:
        bucket = self._sessions.get((tenant_id, user_id))
        if bucket and jti in bucket:
            bucket.remove(jti)

    def revoke_user(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        absolute_seconds: int,
    ) -> None:
        _ = absolute_seconds
        key = (tenant_id, user_id)
        self._sessions.pop(key, None)
        self._revoked.add(key)

    def get_membership_gate(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> MembershipGate | None:
        return self._gates.get((tenant_id, user_id))

    def put_membership_gate(
        self,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        gate: MembershipGate,
        ttl_seconds: int,
    ) -> None:
        _ = ttl_seconds
        self._gates[(tenant_id, user_id)] = gate

    def invalidate_membership_gate(self, *, tenant_id: uuid.UUID, user_id: uuid.UUID) -> None:
        self._gates.pop((tenant_id, user_id), None)

    def invalidate_tenant_idle_policy(self, *, tenant_id: uuid.UUID) -> None:
        for key in [k for k in self._gates if k[0] == tenant_id]:
            self._gates.pop(key, None)

    def ping(self) -> bool:
        return True

    def is_enforcing(self) -> bool:
        return True


def _seed_user(engine: Engine) -> tuple[str, str, str]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    slug = f"single-{tenant_id.hex[:8]}"
    email = f"u-{user_id.hex[:8]}@example.com"
    password = "correct-horse-battery"
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'User', 'User', false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :code)"),
            {"t": tenant_id, "id": role_id, "code": ROLE_DISPATCH},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S1', 'Site 1')"),
            {"t": tenant_id, "id": site_id},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": user_id, "r": role_id, "s": site_id},
        )
    return slug, email, password


def test_default_session_max_concurrent_is_one() -> None:
    settings = Settings(_env_file=None, jwt_secret_key="test-jwt-secret-key-minimum-32-characters")
    assert settings.session_max_concurrent == 1
    assert isolated_auth_settings().session_max_concurrent == 1


def test_second_login_evicts_first_session(db_engine: Engine) -> None:
    slug, email, password = _seed_user(db_engine)
    auth_settings = isolated_auth_settings()
    assert auth_settings.session_max_concurrent == 1
    store = _InMemoryEnforcingSessionStore()
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    app.dependency_overrides[get_session_store] = lambda: store

    try:
        with TestClient(app) as client:
            first_token = access_token(client, tenant_slug=slug, email=email, password=password)
            assert client.get("/api/v1/auth/me", headers=bearer_headers(first_token)).status_code == 200

            second_token = access_token(client, tenant_slug=slug, email=email, password=password)
            assert first_token != second_token
            assert client.get("/api/v1/auth/me", headers=bearer_headers(second_token)).status_code == 200

            evicted = client.get("/api/v1/auth/me", headers=bearer_headers(first_token))
            assert evicted.status_code == 401
            assert evicted.json()["error"]["error_code"] == "SESSION_IDLE_TIMEOUT"
            assert store.create_max_concurrents == [1, 1]
    finally:
        app.dependency_overrides.clear()


def test_resolve_auth_context_rejects_missing_jti_when_enforcing() -> None:
    context = AuthContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        email="user@example.com",
        role_codes=(ROLE_DISPATCH,),
        site_role_grants=(),
    )

    class _FakeJwt:
        def validate_detailed(self, token: str) -> ValidatedAccessToken:
            _ = token
            return ValidatedAccessToken(context=context, jti=None, idle_timeout_minutes=None)

    class _FakeMembershipReader:
        def load(self, *, tenant_id: uuid.UUID, user_id: uuid.UUID) -> MembershipGate:
            _ = tenant_id, user_id
            return MembershipGate(is_active=True, session_idle_timeout_minutes=15)

    handler = ResolveAuthContextHandler(
        tokens=_FakeJwt(),  # type: ignore[arg-type]
        sessions=_InMemoryEnforcingSessionStore(),
        memberships=_FakeMembershipReader(),
    )
    with pytest.raises(InvalidTokenError, match="Token jti is required"):
        handler.handle("dummy.jwt.token")


def test_redis_session_store_uses_monotonic_counter_key() -> None:
    registered_scripts: list[str] = []
    script_calls: list[tuple[list[str], list[str]]] = []
    deleted_keys: list[tuple[str, ...]] = []

    class _FakePipeline:
        def __init__(self, client: _FakeRedis) -> None:
            self._client = client

        def __enter__(self) -> _FakePipeline:
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def delete(self, *keys: str) -> _FakePipeline:
            deleted_keys.append(keys)
            return self

        def set(self, *args: Any, **kwargs: Any) -> _FakePipeline:
            _ = args, kwargs
            return self

        def setex(self, *args: Any) -> _FakePipeline:
            _ = args
            return self

        def execute(self) -> list[Any]:
            return []

    class _FakeRedis:
        def register_script(self, script: str):
            registered_scripts.append(script)

            def _runner(*, keys: list[str], args: list[str]) -> Any:
                script_calls.append((keys, args))
                return 1

            return _runner

        def pipeline(self, transaction: bool = True) -> _FakePipeline:
            _ = transaction
            return _FakePipeline(self)

        def zrange(self, key: str, start: int, end: int) -> list[str]:
            _ = key, start, end
            return [str(jti)]

    store = RedisSessionStore(_FakeRedis())  # type: ignore[arg-type]
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    jti = uuid.uuid4()
    store.create(
        tenant_id=tenant_id,
        user_id=user_id,
        jti=jti,
        idle_seconds=600,
        absolute_seconds=3600,
        max_concurrent=1,
    )

    assert "redis.call('INCR', useq)" in registered_scripts[0]
    assert len(script_calls) == 1
    keys, args = script_calls[0]
    assert len(keys) == 3
    assert keys[2].startswith("useq:")
    assert args[1] == str(jti)
    assert args[4] == 1

    store.revoke_user(tenant_id=tenant_id, user_id=user_id, absolute_seconds=3600)
    assert any(keys[2] in deleted for deleted in deleted_keys)
