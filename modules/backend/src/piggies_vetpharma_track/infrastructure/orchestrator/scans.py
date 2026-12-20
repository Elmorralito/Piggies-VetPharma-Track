"""Hatchet cron tasks for lot/VFD expiry and reorder eval (#173 / PVT-004).

Replaces the always-on ``scans`` worker loop with scheduled flows. Domain
entrypoints stay ``run_*_all_tenants`` (one short-lived session per tenant).
Alert-table dedupe + ``scheduled_job_run`` keep dual-run with legacy
``worker-scans`` safe during cutover.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from papita.jobs import HatchetAdapter
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.orchestrator.adapter import CronTaskInput
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.infrastructure.workers.lot_expiry_scan import (
    run_lot_expiry_scan_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.reorder_policy_eval import (
    run_reorder_policy_eval_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.vfd_expiry_scan import (
    run_vfd_expiry_scan_all_tenants,
)

logger = logging.getLogger(__name__)


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def _outcome_counts(outcomes: list[Any]) -> dict[str, int]:
    failed = sum(1 for o in outcomes if getattr(o, "status", None) == "failed")
    return {"tenants": len(outcomes), "failed": failed}


def build_scan_tasks(hatchet: HatchetAdapter, *, settings: Settings | None = None) -> list[Any]:
    """Register lot/VFD/reorder cron tasks through ``HatchetAdapter``."""
    cfg = settings or get_settings()

    def lot_expiry_scan(payload: CronTaskInput, ctx: Any) -> dict[str, int]:
        del payload, ctx
        factory = _session_factory(cfg)
        outcomes = run_lot_expiry_scan_all_tenants(
            session_factory=factory,
            interval_seconds=cfg.lot_expiry_scan_interval_seconds,
        )
        result = _outcome_counts(outcomes)
        logger.info("orchestrator lot-expiry-scan done %s", result)
        return result

    def vfd_expiry_scan(payload: CronTaskInput, ctx: Any) -> dict[str, int]:
        del payload, ctx
        factory = _session_factory(cfg)
        outcomes = run_vfd_expiry_scan_all_tenants(
            session_factory=factory,
            interval_seconds=cfg.vfd_expiry_scan_interval_seconds,
        )
        result = _outcome_counts(outcomes)
        logger.info("orchestrator vfd-expiry-scan done %s", result)
        return result

    def reorder_policy_eval(payload: CronTaskInput, ctx: Any) -> dict[str, int]:
        del payload, ctx
        factory = _session_factory(cfg)
        outcomes = run_reorder_policy_eval_all_tenants(
            session_factory=factory,
            interval_seconds=cfg.reorder_policy_eval_interval_seconds,
        )
        result = _outcome_counts(outcomes)
        logger.info("orchestrator reorder-policy-eval done %s", result)
        return result

    return [
        hatchet.task(
            lot_expiry_scan,
            name="lot-expiry-scan",
            input_model=CronTaskInput,
            on_crons=[cfg.lot_expiry_scan_cron],
            concurrency=1,
            execution_timeout=timedelta(minutes=30),
            schedule_timeout=timedelta(minutes=10),
            retries=1,
        ),
        hatchet.task(
            vfd_expiry_scan,
            name="vfd-expiry-scan",
            input_model=CronTaskInput,
            on_crons=[cfg.vfd_expiry_scan_cron],
            concurrency=1,
            execution_timeout=timedelta(minutes=30),
            schedule_timeout=timedelta(minutes=10),
            retries=1,
        ),
        hatchet.task(
            reorder_policy_eval,
            name="reorder-policy-eval",
            input_model=CronTaskInput,
            on_crons=[cfg.reorder_policy_eval_cron],
            concurrency=1,
            execution_timeout=timedelta(minutes=45),
            schedule_timeout=timedelta(minutes=15),
            retries=1,
        ),
    ]
