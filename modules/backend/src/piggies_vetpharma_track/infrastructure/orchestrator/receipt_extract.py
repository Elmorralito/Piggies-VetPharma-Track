"""Hatchet task + dispatcher for receipt PDF extraction (#171 / PVT-004).

API path stays enqueue-only: persist ``receipt_extraction_run``, then fire this
task. The worker leases via ``FOR UPDATE SKIP LOCKED`` (same semantics as the
legacy poller) so dual-run cutover is safe.

A slow ``receipt-extract-reconcile`` cron drains stranded ``pending`` runs when
enqueue fails (legacy ``worker-receipt-extract`` is off after cutover).
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any
from uuid import UUID

from papita.jobs import HatchetAdapter, InvalidJobInputError, TenantJobInput
from pydantic import ValidationError, field_validator
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.orchestrator.adapter import (
    CronTaskInput,
    build_hatchet_adapter,
    require_uuid_str,
    singleton_cron_concurrency,
)
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.infrastructure.workers.receipt_extraction import (
    run_receipt_extraction_all_tenants,
    run_receipt_extraction_for_tenant,
)

logger = logging.getLogger(__name__)


class ReceiptExtractInput(TenantJobInput):
    """Tenant-scoped handoff from the API after ``queue_extraction`` commits."""

    receipt_import_id: str

    @field_validator("tenant_id", mode="before")
    @classmethod
    def _validate_tenant_uuid(cls, value: Any) -> str:
        return require_uuid_str(value, task_name="receipt-extract", field_name="tenant_id")

    @field_validator("receipt_import_id", mode="before")
    @classmethod
    def _validate_import_uuid(cls, value: Any) -> str:
        return require_uuid_str(value, task_name="receipt-extract", field_name="receipt_import_id")

    @property
    def tenant_uuid(self) -> UUID:
        """Parsed tenant UUID."""
        return UUID(self.tenant_id)

    @property
    def receipt_import_uuid(self) -> UUID:
        """Parsed receipt import UUID."""
        return UUID(self.receipt_import_id)


def parse_receipt_extract_input(raw: Any) -> ReceiptExtractInput:
    """Validate task input; empty / malformed payloads raise ``InvalidJobInputError``."""
    try:
        if isinstance(raw, ReceiptExtractInput):
            return raw
        return ReceiptExtractInput.model_validate(raw or {})
    except ValidationError as exc:
        raise InvalidJobInputError(
            "receipt-extract requires UUID tenant_id and receipt_import_id "
            "(do not trigger on Hatchet Default without a payload)"
        ) from exc


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def build_receipt_extract_task(hatchet: HatchetAdapter) -> Any:
    """Register the event-driven extract task through ``HatchetAdapter``."""

    def receipt_extract(payload: ReceiptExtractInput, ctx: Any) -> dict[str, int]:
        """Lease the requested import's pending run (idempotent)."""
        del ctx
        settings = get_settings()
        factory = _session_factory(settings)
        session = factory()
        try:
            processed = run_receipt_extraction_for_tenant(
                session=session,
                tenant_id=payload.tenant_uuid,
                receipt_import_id=payload.receipt_import_uuid,
            )
            logger.info(
                "orchestrator receipt-extract done tenant_id=%s import_id=%s processed=%s",
                payload.tenant_id,
                payload.receipt_import_id,
                processed,
            )
            return {"processed": processed}
        finally:
            session.close()

    return hatchet.task(
        receipt_extract,
        name="receipt-extract",
        input_model=ReceiptExtractInput,
        execution_timeout=timedelta(minutes=10),
        schedule_timeout=timedelta(minutes=15),
        retries=2,
        concurrency=hatchet.tenant_concurrency(max_runs=2),
        backoff_factor=2.0,
        backoff_max=timedelta(seconds=120),
    )


def build_receipt_extract_reconcile_task(
    hatchet: HatchetAdapter,
    *,
    settings: Settings | None = None,
) -> Any:
    """Register a slow drain for pending runs left behind when enqueue fails."""
    cfg = settings or get_settings()

    def receipt_extract_reconcile(payload: CronTaskInput, ctx: Any) -> dict[str, int]:
        del payload, ctx
        factory = _session_factory(cfg)
        processed = run_receipt_extraction_all_tenants(session_factory=factory)
        if processed:
            logger.info("orchestrator receipt-extract-reconcile processed=%s", processed)
        return {"processed": processed}

    return hatchet.task(
        receipt_extract_reconcile,
        name="receipt-extract-reconcile",
        input_model=CronTaskInput,
        on_crons=[cfg.receipt_extract_reconcile_cron],
        concurrency=singleton_cron_concurrency(hatchet),
        execution_timeout=timedelta(minutes=15),
        schedule_timeout=timedelta(minutes=5),
        retries=1,
    )


class _TaskHolder:
    """Lazy singleton for the default Hatchet task (avoids module-level ``global``)."""

    task: Any | None = None


class HatchetReceiptExtractionDispatcher:
    """Fire-and-forget ``receipt-extract`` via ``HatchetAdapter``."""

    def __init__(self, *, task: Any | None = None) -> None:
        self._task = task

    def enqueue_receipt_extraction(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        try:
            task = self._task if self._task is not None else _default_task()
            payload = ReceiptExtractInput(
                tenant_id=str(tenant_id),
                receipt_import_id=str(receipt_import_id),
            )
            ref = task.run(payload.model_dump(mode="json"), wait_for_result=False)
            run_id = getattr(ref, "workflow_run_id", None) or getattr(ref, "run_id", None)
            logger.info(
                "enqueued hatchet receipt-extract tenant_id=%s import_id=%s run_id=%s",
                tenant_id,
                receipt_import_id,
                run_id,
            )
        except Exception:
            # Never fail the HTTP request: pending run remains for reconcile cron.
            logger.warning(
                "failed to enqueue hatchet receipt-extract tenant_id=%s import_id=%s "
                "(reconcile cron will drain pending)",
                tenant_id,
                receipt_import_id,
            )


def _default_task() -> Any:
    if _TaskHolder.task is None:
        _TaskHolder.task = build_receipt_extract_task(build_hatchet_adapter())
    return _TaskHolder.task


def run_orchestrator_heavy_worker(*, slots: int = 1) -> int:
    """Block as a Hatchet worker for CPU-heavy flows (PDF/OCR + Insights jobs)."""
    from piggies_vetpharma_track.infrastructure.orchestrator.insights_jobs import (
        build_insights_job_task,
    )

    hatchet = build_hatchet_adapter(worker_slots=slots)
    settings = get_settings()
    receipt = build_receipt_extract_task(hatchet)
    reconcile = build_receipt_extract_reconcile_task(hatchet, settings=settings)
    insights = build_insights_job_task(hatchet)
    worker = hatchet.worker(
        "piggies-worker-heavy",
        [receipt, reconcile, insights],
        slots=slots,
        labels={"workload": "heavy", "app": "piggies-vetpharma-track"},
    )
    worker.start()
    return 0
