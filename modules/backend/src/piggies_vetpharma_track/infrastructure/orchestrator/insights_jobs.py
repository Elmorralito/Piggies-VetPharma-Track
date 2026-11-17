"""Hatchet heavy task for Insights async export/import (#175)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any
from uuid import UUID

from hatchet_sdk import Context, Hatchet
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.infrastructure.workers.insights_async_job import run_insights_async_job

logger = logging.getLogger(__name__)


class InsightsJobInput(BaseModel):
    """Tenant-scoped handoff after the API commits ``insights_async_job``."""

    tenant_id: str = Field(min_length=1)
    job_id: str = Field(min_length=1)


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def build_insights_job_task(hatchet: Any) -> Any:
    """Register the Insights async job task on a Hatchet client."""

    @hatchet.task(  # type: ignore[untyped-decorator]
        name="insights-async-job",
        input_validator=InsightsJobInput,
        execution_timeout=timedelta(minutes=10),
        schedule_timeout=timedelta(minutes=15),
        retries=1,
        backoff_factor=2.0,
        backoff_max_seconds=60,
    )
    def insights_async_job(payload: InsightsJobInput, ctx: Context) -> dict[str, str]:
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

    return insights_async_job


class _TaskHolder:
    task: Any | None = None


class HatchetInsightsJobDispatcher:
    """Fire-and-forget ``insights-async-job`` via hatchet-sdk."""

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
            logger.exception(
                "failed to enqueue hatchet insights-async-job tenant_id=%s job_id=%s",
                tenant_id,
                job_id,
            )


def _default_task() -> Any:
    if _TaskHolder.task is None:
        _TaskHolder.task = build_insights_job_task(Hatchet())
    return _TaskHolder.task
