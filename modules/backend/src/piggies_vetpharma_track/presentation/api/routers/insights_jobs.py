"""Async Insights export/import jobs (#175)."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.orchestrator import InsightsJobDispatcher
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import INSIGHTS_CONFIGURE, INSIGHTS_EXPORT
from piggies_vetpharma_track.domain.insights import holds_permission
from piggies_vetpharma_track.domain.insights.errors import InsightsJobNotFoundError
from piggies_vetpharma_track.infrastructure.config.settings import get_settings
from piggies_vetpharma_track.infrastructure.persistence.models.insights import (
    INSIGHTS_ASYNC_JOB_KINDS,
    InsightsAsyncJob,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.infrastructure.workers.insights_async_job import (
    command_to_params,
    run_insights_async_job,
)
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_idempotency_gate,
    get_insights_job_dispatcher,
    get_tenant_db_session,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.routers.insights import Command

router = APIRouter(prefix="/v1/insights/jobs", tags=["insights-jobs"])

Context = Annotated[AuthContext, Depends(get_auth_context)]
ExportKind = Literal[
    "export_overview",
    "export_stock",
    "export_waste",
    "export_purchasing",
    "export_purchasing_monthly",
    "export_expiry",
    "export_settings",
]


class JobCreated(BaseModel):
    """Enqueue acknowledgment — poll ``GET /{job_id}`` then fetch artifact."""

    id: UUID
    kind: str
    status: str


class JobStatus(BaseModel):
    """Job progress for the polling client."""

    id: UUID
    kind: str
    status: str
    filename: str | None = None
    content_type: str | None = None
    row_count: int | None = None
    error_message: str | None = None


class SettingsImportBody(BaseModel):
    """Same shape as sync ``POST /settings/import``."""

    tenant_id: UUID | None = None
    overrides: list[dict[str, Any]] = Field(default_factory=list)


def _require(session: Session, context: AuthContext, permission: str, message: str) -> None:
    grants = SqlAlchemySiteRoleGrantRepository(session)
    rows = grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
    stored = grants.stored_permissions(tenant_id=context.tenant_id)
    if not holds_permission(rows, permission, stored=stored):
        raise AuthorizationError(message=message, details={"permission": permission})


def _create_and_dispatch(
    *,
    session: Session,
    context: AuthContext,
    kind: str,
    params: dict[str, Any],
    dispatcher: InsightsJobDispatcher,
) -> JobCreated:
    if kind not in INSIGHTS_ASYNC_JOB_KINDS:
        raise ValueError(f"unsupported kind: {kind}")
    job = InsightsAsyncJob(
        tenant_id=context.tenant_id,
        kind=kind,
        status="queued",
        requested_by_user_id=context.user_id,
        params=params,
    )
    session.add(job)
    session.flush()
    job_id = job.id
    session.commit()
    settings = get_settings()
    if settings.orchestrator_insights_jobs_enabled:
        dispatcher.enqueue_insights_job(tenant_id=context.tenant_id, job_id=job_id)
    else:
        # Fallback: process inline so labs without Hatchet still get a terminal status.
        run_session = session
        run_insights_async_job(session=run_session, tenant_id=context.tenant_id, job_id=job_id)
    refreshed = session.get(InsightsAsyncJob, (context.tenant_id, job_id))
    assert refreshed is not None
    return JobCreated(id=refreshed.id, kind=refreshed.kind, status=refreshed.status)


@router.post("/export/{kind}", response_model=JobCreated, status_code=status.HTTP_202_ACCEPTED)
def enqueue_export(  # pylint: disable=too-many-positional-arguments
    kind: ExportKind,
    context: Context,
    command: Command,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    dispatcher: Annotated[InsightsJobDispatcher, Depends(get_insights_job_dispatcher)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> JobCreated | JSONResponse:
    """Queue a CSV (or settings JSON) export; poll status then download artifact."""
    if kind == "export_settings":
        _require(
            session,
            context,
            INSIGHTS_CONFIGURE,
            "Exporting Insights settings needs the insights.configure permission",
        )
        params: dict[str, Any] = {}
    else:
        _require(
            session,
            context,
            INSIGHTS_EXPORT,
            "Exporting Insights needs the insights.export permission",
        )
        params = command_to_params(command)

    def execute() -> tuple[int, JobCreated]:
        created = _create_and_dispatch(
            session=session,
            context=context,
            kind=kind,
            params=params,
            dispatcher=dispatcher,
        )
        return status.HTTP_202_ACCEPTED, created

    return gate.run(payload={"kind": kind, "params": params}, execute=execute)


@router.post("/import/settings", response_model=JobCreated, status_code=status.HTTP_202_ACCEPTED)
def enqueue_settings_import(
    body: SettingsImportBody,
    context: Context,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    dispatcher: Annotated[InsightsJobDispatcher, Depends(get_insights_job_dispatcher)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> JobCreated | JSONResponse:
    """Queue a settings import; poll status for applied count in the artifact."""
    _require(
        session,
        context,
        INSIGHTS_CONFIGURE,
        "Importing Insights settings needs the insights.configure permission",
    )
    params = {
        "tenant_id": str(body.tenant_id) if body.tenant_id else None,
        "overrides": body.overrides,
    }

    def execute() -> tuple[int, JobCreated]:
        created = _create_and_dispatch(
            session=session,
            context=context,
            kind="import_settings",
            params=params,
            dispatcher=dispatcher,
        )
        return status.HTTP_202_ACCEPTED, created

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.get("/{job_id}", response_model=JobStatus)
def get_job(
    job_id: UUID,
    context: Context,
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> JobStatus:
    """Poll job status (tenant-scoped)."""
    job = session.get(InsightsAsyncJob, (context.tenant_id, job_id))
    if job is None:
        raise InsightsJobNotFoundError("Insights job not found", details={"job_id": str(job_id)})
    if job.requested_by_user_id != context.user_id:
        _require(
            session,
            context,
            INSIGHTS_CONFIGURE if "settings" in job.kind else INSIGHTS_EXPORT,
            "Viewing this Insights job needs the matching Insights permission",
        )
    return JobStatus(
        id=job.id,
        kind=job.kind,
        status=job.status,
        filename=job.filename,
        content_type=job.content_type,
        row_count=job.row_count,
        error_message=job.error_message,
    )


@router.get("/{job_id}/artifact")
def get_artifact(
    job_id: UUID,
    context: Context,
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> Response:
    """Download the job artifact when status is ``succeeded``."""
    job = session.get(InsightsAsyncJob, (context.tenant_id, job_id))
    if job is None:
        raise InsightsJobNotFoundError("Insights job not found", details={"job_id": str(job_id)})
    if job.requested_by_user_id != context.user_id:
        _require(
            session,
            context,
            INSIGHTS_CONFIGURE if "settings" in job.kind else INSIGHTS_EXPORT,
            "Downloading this Insights artifact needs the matching Insights permission",
        )
    if job.status != "succeeded" or job.artifact_text is None:
        raise InsightsJobNotFoundError(
            "Insights job artifact is not ready",
            details={"job_id": str(job_id), "status": job.status},
        )
    headers = {}
    if job.filename:
        headers["Content-Disposition"] = f'attachment; filename="{job.filename}"'
    return Response(
        content=job.artifact_text,
        media_type=job.content_type or "text/plain",
        headers=headers,
    )
