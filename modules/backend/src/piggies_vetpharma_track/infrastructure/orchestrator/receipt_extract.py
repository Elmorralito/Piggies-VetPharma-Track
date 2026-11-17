"""Hatchet task + dispatcher for receipt PDF extraction (#171).

API path stays enqueue-only: persist ``receipt_extraction_run``, then fire this
task. The worker leases via ``FOR UPDATE SKIP LOCKED`` (same semantics as the
legacy poller) so dual-run cutover is safe.
"""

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
from piggies_vetpharma_track.infrastructure.workers.receipt_extraction import (
    run_receipt_extraction_for_tenant,
)

logger = logging.getLogger(__name__)


class ReceiptExtractInput(BaseModel):
    """Tenant-scoped handoff from the API after ``queue_extraction`` commits."""

    tenant_id: str = Field(min_length=1)
    receipt_import_id: str = Field(min_length=1)


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def build_receipt_extract_task(hatchet: Any) -> Any:
    """Register the standalone extract task on a Hatchet client."""

    @hatchet.task(  # type: ignore[untyped-decorator]
        name="receipt-extract",
        input_validator=ReceiptExtractInput,
        execution_timeout=timedelta(minutes=10),
        schedule_timeout=timedelta(minutes=15),
        retries=2,
        backoff_factor=2.0,
        backoff_max_seconds=120,
    )
    def receipt_extract(payload: ReceiptExtractInput, ctx: Context) -> dict[str, int]:
        """Lease and finish one pending run for the tenant (idempotent)."""
        del ctx  # Hatchet requires the Context parameter.
        tenant_id = UUID(payload.tenant_id)
        settings = get_settings()
        factory = _session_factory(settings)
        session = factory()
        try:
            processed = run_receipt_extraction_for_tenant(session=session, tenant_id=tenant_id)
            logger.info(
                "orchestrator receipt-extract done tenant_id=%s import_id=%s processed=%s",
                payload.tenant_id,
                payload.receipt_import_id,
                processed,
            )
            return {"processed": processed}
        finally:
            session.close()

    return receipt_extract


class _TaskHolder:
    """Lazy singleton for the default Hatchet task (avoids module-level ``global``)."""

    task: Any | None = None


class HatchetReceiptExtractionDispatcher:
    """Fire-and-forget ``receipt-extract`` via hatchet-sdk (requires client token)."""

    def __init__(self, *, task: Any | None = None) -> None:
        self._task = task

    def enqueue_receipt_extraction(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        try:
            task = self._task if self._task is not None else _default_task()
            payload = ReceiptExtractInput(
                tenant_id=str(tenant_id),
                receipt_import_id=str(receipt_import_id),
            )
            task.run(payload, wait_for_result=False)
        except Exception:
            # Never fail the HTTP request: pending run remains for poller / retry.
            logger.exception(
                "failed to enqueue hatchet receipt-extract tenant_id=%s import_id=%s",
                tenant_id,
                receipt_import_id,
            )


def _default_task() -> Any:
    if _TaskHolder.task is None:
        _TaskHolder.task = build_receipt_extract_task(Hatchet())
    return _TaskHolder.task


def run_orchestrator_heavy_worker(*, slots: int = 1) -> int:
    """Block as a Hatchet worker for CPU-heavy flows (PDF/OCR + Insights jobs)."""
    from piggies_vetpharma_track.infrastructure.orchestrator.insights_jobs import (
        build_insights_job_task,
    )

    hatchet = Hatchet()
    receipt = build_receipt_extract_task(hatchet)
    insights = build_insights_job_task(hatchet)
    worker = hatchet.worker(
        name="piggies-worker-heavy",
        slots=slots,
        labels={"workload": "heavy", "app": "piggies-vetpharma-track"},
        workflows=[receipt, insights],
    )
    worker.start()
    return 0
