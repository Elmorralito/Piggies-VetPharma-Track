"""Hatchet task + dispatcher for receipt PDF extraction (#171).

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

from hatchet_sdk import (
    ConcurrencyExpression,
    ConcurrencyLimitStrategy,
    Context,
    EmptyModel,
    Hatchet,
    NonRetryableException,
)
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.infrastructure.workers.receipt_extraction import (
    run_receipt_extraction_all_tenants,
    run_receipt_extraction_for_tenant,
)

logger = logging.getLogger(__name__)

_RECONCILE_CONCURRENCY = ConcurrencyExpression(
    expression="'constant'",
    max_runs=1,
    # Keep an in-flight drain; drop a new tick rather than cancelling OCR mid-PDF.
    limit_strategy=ConcurrencyLimitStrategy.CANCEL_NEWEST,
)


class ReceiptExtractInput(BaseModel):
    """Tenant-scoped handoff from the API after ``queue_extraction`` commits."""

    tenant_id: UUID
    receipt_import_id: UUID


def parse_receipt_extract_input(raw: Any) -> ReceiptExtractInput:
    """Validate task input; empty / malformed payloads must not retry."""
    try:
        if isinstance(raw, ReceiptExtractInput):
            return raw
        return ReceiptExtractInput.model_validate(raw or {})
    except ValidationError as exc:
        raise NonRetryableException(
            "receipt-extract requires UUID tenant_id and receipt_import_id "
            "(do not trigger on Hatchet Default without a payload)"
        ) from exc


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def build_receipt_extract_task(hatchet: Any) -> Any:
    """Register the event-driven extract task on a Hatchet client."""

    @hatchet.task(  # type: ignore[untyped-decorator]
        name="receipt-extract",
        # Validate inside the task so missing/invalid fields raise NonRetryableException
        # (SDK input_validator ValidationError was retried and looked like infra failure).
        execution_timeout=timedelta(minutes=10),
        schedule_timeout=timedelta(minutes=15),
        retries=2,
        backoff_factor=2.0,
        backoff_max_seconds=120,
    )
    def receipt_extract(payload: EmptyModel, ctx: Context) -> dict[str, int]:
        """Lease the requested import's pending run (idempotent)."""
        del ctx
        # EmptyModel(extra=allow) carries the run payload fields.
        parsed = parse_receipt_extract_input(payload.model_dump())
        settings = get_settings()
        factory = _session_factory(settings)
        session = factory()
        try:
            processed = run_receipt_extraction_for_tenant(
                session=session,
                tenant_id=parsed.tenant_id,
                receipt_import_id=parsed.receipt_import_id,
            )
            logger.info(
                "orchestrator receipt-extract done tenant_id=%s import_id=%s processed=%s",
                parsed.tenant_id,
                parsed.receipt_import_id,
                processed,
            )
            return {"processed": processed}
        finally:
            session.close()

    return receipt_extract


def build_receipt_extract_reconcile_task(hatchet: Any, *, settings: Settings | None = None) -> Any:
    """Register a slow drain for pending runs left behind when enqueue fails."""
    cfg = settings or get_settings()

    @hatchet.task(  # type: ignore[untyped-decorator]
        name="receipt-extract-reconcile",
        on_crons=[cfg.receipt_extract_reconcile_cron],
        concurrency=_RECONCILE_CONCURRENCY,
        execution_timeout=timedelta(minutes=15),
        schedule_timeout=timedelta(minutes=5),
        retries=1,
    )
    def receipt_extract_reconcile(payload: EmptyModel, ctx: Context) -> dict[str, int]:
        del payload, ctx
        factory = _session_factory(cfg)
        processed = run_receipt_extraction_all_tenants(session_factory=factory)
        if processed:
            logger.info("orchestrator receipt-extract-reconcile processed=%s", processed)
        return {"processed": processed}

    return receipt_extract_reconcile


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
                tenant_id=tenant_id,
                receipt_import_id=receipt_import_id,
            )
            # Dict input matches EmptyModel task registration (extra=allow).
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
            logger.exception(
                "failed to enqueue hatchet receipt-extract tenant_id=%s import_id=%s "
                "(reconcile cron will drain pending)",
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
    settings = get_settings()
    receipt = build_receipt_extract_task(hatchet)
    reconcile = build_receipt_extract_reconcile_task(hatchet, settings=settings)
    insights = build_insights_job_task(hatchet)
    worker = hatchet.worker(
        name="piggies-worker-heavy",
        slots=slots,
        labels={"workload": "heavy", "app": "piggies-vetpharma-track"},
        workflows=[receipt, reconcile, insights],
    )
    worker.start()
    return 0
