"""Hatchet heavy task for Insights async export/import (#175 / PVT-004)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any
from uuid import UUID

from papita.jobs import HatchetAdapter, TenantJobInput
from pydantic import field_validator
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.orchestrator.adapter import (
    build_hatchet_adapter,
    require_uuid_str,
)
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.infrastructure.workers.insights_async_job import run_insights_async_job

logger = logging.getLogger(__name__)


class InsightsJobInput(TenantJobInput):
    """Tenant-scoped handoff after the API commits ``insights_async_job``."""

    job_id: str

    @field_validator("tenant_id", mode="before")
    @classmethod
    def _validate_tenant_uuid(cls, value: Any) -> str:
        return require_uuid_str(value, task_name="insights-async-job", field_name="tenant_id")

    @field_validator("job_id", mode="before")
    @classmethod
    def _validate_job_uuid(cls, value: Any) -> str:
        return require_uuid_str(value, task_name="insights-async-job", field_name="job_id")


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def build_insights_job_task(hatchet: HatchetAdapter) -> Any:
    """Register the Insights async job task through ``HatchetAdapter``."""

    def insights_async_job(payload: InsightsJobInput, ctx: Any) -> dict[str, str]:
        del ctx
        settings = get_settings()
        factory = _session_factory(settings)
        session = factory()
        try:
            status = run_insights_async_job(
                session=session,
                tenant_id=UUID(payload.tenant_id),
                job_id=UUID(payload.job_id),
            )
            return {"status": status}
        finally:
            session.close()

    return hatchet.task(
        insights_async_job,
        name="insights-async-job",
        input_model=InsightsJobInput,
        execution_timeout=timedelta(minutes=10),
        schedule_timeout=timedelta(minutes=15),
        retries=1,
        concurrency=hatchet.tenant_concurrency(max_runs=2),
        backoff_factor=2.0,
        backoff_max=timedelta(seconds=60),
    )


class _TaskHolder:
    task: Any | None = None


class HatchetInsightsJobDispatcher:
    """Fire-and-forget ``insights-async-job`` via ``HatchetAdapter``."""

    def __init__(self, *, task: Any | None = None) -> None:
        self._task = task

    def enqueue_insights_job(self, *, tenant_id: UUID, job_id: UUID) -> None:
        try:
            task = self._task if self._task is not None else _default_task()
            task.run(
                InsightsJobInput(tenant_id=str(tenant_id), job_id=str(job_id)),
                wait_for_result=False,
            )
        except Exception:
            logger.warning(
                "failed to enqueue hatchet insights-async-job tenant_id=%s job_id=%s",
                tenant_id,
                job_id,
            )


def _default_task() -> Any:
    if _TaskHolder.task is None:
        _TaskHolder.task = build_insights_job_task(build_hatchet_adapter())
    return _TaskHolder.task
