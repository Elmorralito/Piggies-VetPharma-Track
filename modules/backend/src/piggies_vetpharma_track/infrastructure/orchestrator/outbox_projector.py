"""Hatchet high-frequency cron tasks for outbox relay + stock projector (#174).

Preserves ``FOR UPDATE SKIP LOCKED`` / advisory-lock semantics from the legacy
pollers. Cognito Admin sink stays out of the API path. Dual-run with
``worker-outbox`` / ``worker-projector`` is safe during cutover.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from hatchet_sdk import ConcurrencyExpression, ConcurrencyLimitStrategy, Context, EmptyModel
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.infrastructure.workers.outbox_relay import (
    run_outbox_relay_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.stock_projector import (
    run_stock_projector_all_tenants,
)

logger = logging.getLogger(__name__)

# Skip a new tick while one is running. CANCEL_IN_PROGRESS + */30 cancelled work
# still inside the 90s execution window and recreated cancel storms under Lite.
# GROUP_ROUND_ROBIN previously piled SCHEDULING_TIMED_OUT behind concurrency=1.
_RELAY_CONCURRENCY = ConcurrencyExpression(
    expression="'constant'",
    max_runs=1,
    limit_strategy=ConcurrencyLimitStrategy.CANCEL_NEWEST,
)


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def _compose_outbox_sink(settings: Settings, factory: sessionmaker[Session]) -> Any:
    from piggies_vetpharma_track.infrastructure.auth.cognito_admin import build_cognito_admin
    from piggies_vetpharma_track.infrastructure.workers.platform_identity_sink import (
        compose_outbox_sink,
    )

    return compose_outbox_sink(
        session_factory=factory,
        cognito_admin=build_cognito_admin(
            issuer_url=settings.cognito_issuer_url,
            user_pool_id=settings.cognito_user_pool_id,
            access_key_id=settings.cognito_admin_access_key_id,
            secret_access_key=settings.cognito_admin_secret_access_key.get_secret_value(),
        ),
        invite_tenant_slugs=settings.cognito_invite_allowed_slugs(),
    )


def build_outbox_projector_tasks(hatchet: Any, *, settings: Settings | None = None) -> list[Any]:
    """Register outbox + projector cron tasks (6-field; default */60)."""
    cfg = settings or get_settings()

    @hatchet.task(  # type: ignore[untyped-decorator]
        name="outbox-relay",
        on_crons=[cfg.outbox_relay_cron],
        concurrency=_RELAY_CONCURRENCY,
        execution_timeout=timedelta(seconds=90),
        schedule_timeout=timedelta(minutes=2),
        retries=1,
    )
    def outbox_relay(payload: EmptyModel, ctx: Context) -> dict[str, int]:
        del payload, ctx
        factory = _session_factory(cfg)
        sink = _compose_outbox_sink(cfg, factory)
        outcomes = run_outbox_relay_all_tenants(session_factory=factory, sink=sink)
        claimed = sum(o.claimed for o in outcomes)
        published = sum(o.published for o in outcomes)
        failed = sum(o.failed for o in outcomes)
        if claimed or failed:
            logger.info(
                "orchestrator outbox-relay claimed=%s published=%s failed=%s tenants=%s",
                claimed,
                published,
                failed,
                len(outcomes),
            )
        return {
            "tenants": len(outcomes),
            "claimed": claimed,
            "published": published,
            "failed": failed,
        }

    @hatchet.task(  # type: ignore[untyped-decorator]
        name="stock-projector",
        on_crons=[cfg.stock_projector_cron],
        concurrency=_RELAY_CONCURRENCY,
        execution_timeout=timedelta(seconds=90),
        schedule_timeout=timedelta(minutes=2),
        retries=1,
    )
    def stock_projector(payload: EmptyModel, ctx: Context) -> dict[str, int]:
        del payload, ctx
        factory = _session_factory(cfg)
        outcomes = run_stock_projector_all_tenants(session_factory=factory)
        processed = sum(o.processed for o in outcomes)
        if processed:
            logger.info(
                "orchestrator stock-projector processed=%s tenants=%s",
                processed,
                len(outcomes),
            )
        return {"tenants": len(outcomes), "processed": processed}

    return [outbox_relay, stock_projector]
