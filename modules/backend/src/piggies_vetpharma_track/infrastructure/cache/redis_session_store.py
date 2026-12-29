"""Redis session activity store for sliding idle timeout.

Keys (all TTL-bounded):
  sess:{tenant}:{jti}           → user_id (idle TTL, refreshed on touch)
  usess:{tenant}:{user}         → ZSET score=unix_ts member=jti (absolute TTL)
  urevoked:{tenant}:{user}      → 1 until absolute JWT life after deactivate
  memb:{tenant}:{user}          → "{active}:{idle_minutes}" short TTL gate cache

When Redis is unavailable at call time, touch fails closed if the store was
constructed with a live client; create/revoke raise so callers can fail closed.
"""

from __future__ import annotations

import logging
from uuid import UUID

from redis import Redis
from redis.exceptions import RedisError

from piggies_vetpharma_track.application.ports.membership_status import MembershipGate
from piggies_vetpharma_track.application.ports.session_store import SessionStore

logger = logging.getLogger(__name__)

# Atomic create + monotonic sequence + concurrency eviction (closes TOCTOU and same-ms ties).
_CREATE_LUA = """
local sess = KEYS[1]
local usess = KEYS[2]
local useq = KEYS[3]
local user_id = ARGV[1]
local jti = ARGV[2]
local idle = tonumber(ARGV[3])
local absolute = tonumber(ARGV[4])
local max_concurrent = tonumber(ARGV[5])
local seq = redis.call('INCR', useq)
redis.call('EXPIRE', useq, absolute)
redis.call('SET', sess, user_id, 'EX', idle)
redis.call('ZADD', usess, seq, jti)
redis.call('EXPIRE', usess, absolute)
local overflow = redis.call('ZCARD', usess) - max_concurrent
if overflow > 0 then
  local stale = redis.call('ZRANGE', usess, 0, overflow - 1)
  for _, member in ipairs(stale) do
    redis.call('DEL', 'sess:' .. ARGV[6] .. ':' .. member)
    redis.call('ZREM', usess, member)
  end
end
return 1
"""


class NullSessionStore:
    """No Redis: idle enforcement off (absolute JWT + DB membership gate)."""

    def create(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
        idle_seconds: int,
        absolute_seconds: int,
        max_concurrent: int,
    ) -> None:
        del tenant_id, user_id, jti, idle_seconds, absolute_seconds, max_concurrent

    def touch(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
        idle_seconds: int,
    ) -> bool:
        del tenant_id, user_id, jti, idle_seconds
        return True

    def revoke_session(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
    ) -> None:
        del tenant_id, user_id, jti

    def revoke_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        absolute_seconds: int,
    ) -> None:
        del tenant_id, user_id, absolute_seconds

    def get_membership_gate(  # pylint: disable=useless-return
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> MembershipGate | None:
        del tenant_id, user_id
        return None

    def put_membership_gate(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        gate: MembershipGate,
        ttl_seconds: int,
    ) -> None:
        del tenant_id, user_id, gate, ttl_seconds

    def invalidate_membership_gate(self, *, tenant_id: UUID, user_id: UUID) -> None:
        del tenant_id, user_id

    def invalidate_tenant_idle_policy(self, *, tenant_id: UUID) -> None:
        del tenant_id

    def ping(self) -> bool:
        return True

    def is_enforcing(self) -> bool:
        return False


class RedisSessionStore:
    """Sliding idle sessions with per-user concurrency cap."""

    def __init__(self, client: Redis, *, touch_min_interval_seconds: int = 30) -> None:
        self._redis = client
        self._touch_min_interval = max(5, touch_min_interval_seconds)
        self._create_script = client.register_script(_CREATE_LUA)

    def create(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
        idle_seconds: int,
        absolute_seconds: int,
        max_concurrent: int,
    ) -> None:
        idle = max(60, idle_seconds)
        absolute = max(idle, absolute_seconds)
        try:
            self._create_script(
                keys=[
                    _sess_key(tenant_id, jti),
                    _usess_key(tenant_id, user_id),
                    _useq_key(tenant_id, user_id),
                ],
                args=[
                    str(user_id),
                    str(jti),
                    idle,
                    absolute,
                    max(1, max_concurrent),
                    str(tenant_id),
                ],
            )
        except RedisError:
            logger.exception("session create failed jti=%s", jti)
            raise

    def touch(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
        idle_seconds: int,
    ) -> bool:
        idle = max(60, idle_seconds)
        sess = _sess_key(tenant_id, jti)
        revoked = _urevoked_key(tenant_id, user_id)
        try:
            # One RTT: EXISTS revoked + TTL + GET (pipeline).
            pipe = self._redis.pipeline(transaction=False)
            pipe.exists(revoked)
            pipe.ttl(sess)
            pipe.get(sess)
            exists_revoked, ttl, owner = pipe.execute()
            if int(exists_revoked or 0) > 0:
                return False
            ttl_i = int(ttl) if ttl is not None else -2
            if ttl_i == -2 or owner is None:
                return False
            if isinstance(owner, bytes):
                owner = owner.decode()
            if str(owner) != str(user_id):
                return False
            # Throttle writes: only refresh when remaining TTL dipped enough.
            needs_refresh = ttl_i == -1 or ttl_i <= idle - self._touch_min_interval
            if needs_refresh:
                refreshed = bool(self._redis.expire(sess, idle))
                return refreshed
            return True
        except RedisError:
            logger.exception("session touch failed jti=%s", jti)
            # Fail closed: idle policy must not silently widen.
            return False

    def revoke_session(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        jti: UUID,
    ) -> None:
        try:
            pipe = self._redis.pipeline(transaction=True)
            pipe.delete(_sess_key(tenant_id, jti))
            pipe.zrem(_usess_key(tenant_id, user_id), str(jti))
            pipe.execute()
        except RedisError:
            logger.exception("session revoke_session failed jti=%s", jti)
            raise

    def revoke_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        absolute_seconds: int,
    ) -> None:
        absolute = max(60, absolute_seconds)
        usess = _usess_key(tenant_id, user_id)
        try:
            members = self._redis.zrange(usess, 0, -1)
            pipe = self._redis.pipeline(transaction=True)
            pipe.set(_urevoked_key(tenant_id, user_id), "1", ex=absolute)
            for member in members:
                jti_raw = member.decode() if isinstance(member, bytes) else str(member)
                try:
                    jti = UUID(jti_raw)
                except ValueError:
                    continue
                pipe.delete(_sess_key(tenant_id, jti))
            pipe.delete(usess)
            pipe.delete(_useq_key(tenant_id, user_id))
            pipe.delete(_memb_key(tenant_id, user_id))
            pipe.execute()
        except RedisError:
            logger.exception("session revoke failed user_id=%s", user_id)
            raise

    def get_membership_gate(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
    ) -> MembershipGate | None:
        try:
            raw = self._redis.get(_memb_key(tenant_id, user_id))
        except RedisError:
            logger.exception("membership gate get failed")
            return None
        if raw is None:
            return None
        text = raw.decode() if isinstance(raw, bytes) else str(raw)
        try:
            active_s, idle_s = text.split(":", 1)
            return MembershipGate(
                is_active=active_s == "1",
                session_idle_timeout_minutes=max(5, min(240, int(idle_s))),
            )
        except ValueError, TypeError:
            return None

    def put_membership_gate(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        gate: MembershipGate,
        ttl_seconds: int,
    ) -> None:
        payload = f"{1 if gate.is_active else 0}:{gate.session_idle_timeout_minutes}"
        try:
            self._redis.set(_memb_key(tenant_id, user_id), payload, ex=max(5, ttl_seconds))
        except RedisError:
            logger.exception("membership gate put failed")

    def invalidate_membership_gate(self, *, tenant_id: UUID, user_id: UUID) -> None:
        try:
            self._redis.delete(_memb_key(tenant_id, user_id))
        except RedisError:
            logger.exception("membership gate invalidate failed")

    def invalidate_tenant_idle_policy(self, *, tenant_id: UUID) -> None:
        # Scan memb keys for tenant — bounded SCAN; best-effort on settings change.
        pattern = f"memb:{tenant_id}:*"
        try:
            cursor = 0
            while True:
                cursor, keys = self._redis.scan(cursor=cursor, match=pattern, count=100)
                if keys:
                    self._redis.delete(*keys)
                if cursor == 0:
                    break
        except RedisError:
            logger.exception("tenant idle cache invalidate failed tenant_id=%s", tenant_id)

    def ping(self) -> bool:
        try:
            return bool(self._redis.ping())
        except RedisError:
            return False

    def is_enforcing(self) -> bool:
        return True


def build_session_store(redis_url: str) -> SessionStore:
    """Build Redis store when URL set; otherwise null (absolute JWT only)."""
    cleaned = redis_url.strip()
    if not cleaned:
        return NullSessionStore()
    client = Redis.from_url(cleaned, decode_responses=False)
    return RedisSessionStore(client)


def _sess_key(tenant_id: UUID, jti: UUID) -> str:
    return f"sess:{tenant_id}:{jti}"


def _usess_key(tenant_id: UUID, user_id: UUID) -> str:
    return f"usess:{tenant_id}:{user_id}"


def _useq_key(tenant_id: UUID, user_id: UUID) -> str:
    return f"useq:{tenant_id}:{user_id}"


def _urevoked_key(tenant_id: UUID, user_id: UUID) -> str:
    return f"urevoked:{tenant_id}:{user_id}"


def _memb_key(tenant_id: UUID, user_id: UUID) -> str:
    return f"memb:{tenant_id}:{user_id}"
