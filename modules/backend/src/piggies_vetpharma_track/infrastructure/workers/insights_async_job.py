"""Run one Insights async export/import job (#175)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccessResolver
from piggies_vetpharma_track.application.use_cases.insights_phase7 import (
    ExportConfigurationHandler,
    FxPolicyHandler,
    ImportConfigurationHandler,
    TemplateOverride,
)
from piggies_vetpharma_track.application.use_cases.insights_reads import (
    ExpiryHandler,
    OverviewHandler,
    PurchasingHandler,
    PurchasingMonthlyHandler,
    StockHandler,
    WasteHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_support import (
    CoverScenario,
    InsightsReadCommand,
)
from piggies_vetpharma_track.domain.insights.query import InsightsFilters
from piggies_vetpharma_track.infrastructure.persistence.models.insights import InsightsAsyncJob
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import (
    SqlAlchemyInsightsQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights_admin import (
    SqlAlchemyInsightsAdminRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights_config import (
    SqlAlchemyInsightsConfigRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights_phase7 import (
    SqlAlchemyInsightsPhase7Repository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_settings_repository import (
    SqlAlchemyTenantSettingsRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.presentation.api.insights_csv import row_count, to_csv
from piggies_vetpharma_track.presentation.api.schemas.insights import (
    ExpiryInsightsResponse,
    MonthlyPurchasingResponse,
    OverviewInsightsResponse,
    PurchasingInsightsResponse,
    StockInsightsResponse,
    WasteInsightsResponse,
)

logger = logging.getLogger(__name__)

_EXPORT_KINDS = frozenset(
    {
        "export_overview",
        "export_stock",
        "export_waste",
        "export_purchasing",
        "export_purchasing_monthly",
        "export_expiry",
    }
)


def _uuid_set(raw: Any) -> frozenset[UUID]:
    if not raw:
        return frozenset()
    return frozenset(UUID(str(item)) for item in raw)


def command_from_params(params: dict[str, Any]) -> InsightsReadCommand:
    """Rebuild the shared Insights read command from stored job params."""
    scenario_raw = params.get("scenario") or {}
    return InsightsReadCommand(
        filters=InsightsFilters(
            site_ids=_uuid_set(params.get("site_id")),
            barn_ids=_uuid_set(params.get("barn_id")),
            item_ids=_uuid_set(params.get("item_id")),
            item_classes=frozenset(str(item) for item in (params.get("item_class") or ())),
            reference_product_ids=_uuid_set(params.get("reference_product_id")),
            supplier_ids=_uuid_set(params.get("supplier_id")),
            stage_ids=_uuid_set(params.get("stage_id")),
            currency=params.get("currency"),
        ),
        start=date.fromisoformat(params["from"]) if params.get("from") else None,
        end=date.fromisoformat(params["to"]) if params.get("to") else None,
        group_by=str(params.get("group_by") or "none"),
        bucket=params.get("bucket"),
        limit=int(params.get("limit") or 50),
        as_of=datetime.fromisoformat(params["as_of"]) if params.get("as_of") else None,
        statuses=tuple(str(item) for item in (params.get("status") or ())),
        scenario=CoverScenario(
            min_days=scenario_raw.get("min_days"),
            max_days=scenario_raw.get("max_days"),
            basis=scenario_raw.get("basis"),
        ),
    )


def command_to_params(command: InsightsReadCommand) -> dict[str, Any]:
    """Serialize InsightsReadCommand for the job row."""
    return {
        "site_id": [str(item) for item in sorted(command.filters.site_ids, key=str)],
        "barn_id": [str(item) for item in sorted(command.filters.barn_ids, key=str)],
        "item_id": [str(item) for item in sorted(command.filters.item_ids, key=str)],
        "item_class": sorted(command.filters.item_classes),
        "reference_product_id": [str(item) for item in sorted(command.filters.reference_product_ids, key=str)],
        "supplier_id": [str(item) for item in sorted(command.filters.supplier_ids, key=str)],
        "stage_id": [str(item) for item in sorted(command.filters.stage_ids, key=str)],
        "currency": command.filters.currency,
        "from": command.start.isoformat() if command.start else None,
        "to": command.end.isoformat() if command.end else None,
        "group_by": command.group_by,
        "bucket": command.bucket,
        "limit": command.limit,
        "as_of": command.as_of.isoformat() if command.as_of else None,
        "status": list(command.statuses),
        "scenario": {
            "min_days": command.scenario.min_days,
            "max_days": command.scenario.max_days,
            "basis": command.scenario.basis,
        },
    }


def _access(session: Session) -> InsightsAccessResolver:
    return InsightsAccessResolver(
        grants=SqlAlchemySiteRoleGrantRepository(session),
        config=SqlAlchemyInsightsConfigRepository(session),
        tenant_settings=SqlAlchemyTenantSettingsRepository(session),
    )


def _csv_artifact(*, name: str, payload: Any) -> tuple[str, str, int]:
    body = to_csv(payload.model_dump(mode="json", exclude_none=True))
    return f"{name}.csv", body, row_count(body)


def _run_export(  # pylint: disable=too-many-locals
    session: Session, job: InsightsAsyncJob
) -> tuple[str, str, str, int]:
    command = command_from_params(job.params)
    access = _access(session)
    query = SqlAlchemyInsightsQuery(session)
    user_id = job.requested_by_user_id
    tenant_id = job.tenant_id
    if job.kind == "export_overview":
        fx = FxPolicyHandler(
            repo=SqlAlchemyInsightsPhase7Repository(session),
            grants=SqlAlchemySiteRoleGrantRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        overview = OverviewHandler(
            access=access,
            query=query,
            expiry=ExpiryHandler(access=access, query=query),
            fx=fx,
        ).handle(tenant_id=tenant_id, user_id=user_id, command=command)
        filename, body, rows = _csv_artifact(
            name="insights-overview",
            payload=OverviewInsightsResponse.model_validate(overview),
        )
    elif job.kind == "export_stock":
        stock = StockHandler(access=access, query=query).handle(tenant_id=tenant_id, user_id=user_id, command=command)
        filename, body, rows = _csv_artifact(
            name="insights-stock",
            payload=StockInsightsResponse.model_validate(stock),
        )
    elif job.kind == "export_waste":
        waste = WasteHandler(access=access, query=query).handle(tenant_id=tenant_id, user_id=user_id, command=command)
        filename, body, rows = _csv_artifact(
            name="insights-waste",
            payload=WasteInsightsResponse.model_validate(waste),
        )
    elif job.kind == "export_purchasing":
        purchasing = PurchasingHandler(access=access, query=query).handle(
            tenant_id=tenant_id, user_id=user_id, command=command
        )
        filename, body, rows = _csv_artifact(
            name="insights-purchasing",
            payload=PurchasingInsightsResponse.model_validate(purchasing),
        )
    elif job.kind == "export_purchasing_monthly":
        monthly = PurchasingMonthlyHandler(access=access, query=query).handle(
            tenant_id=tenant_id, user_id=user_id, command=command
        )
        filename, body, rows = _csv_artifact(
            name="insights-purchasing-monthly",
            payload=MonthlyPurchasingResponse.model_validate(monthly),
        )
    elif job.kind == "export_expiry":
        expiry = ExpiryHandler(access=access, query=query).handle(tenant_id=tenant_id, user_id=user_id, command=command)
        filename, body, rows = _csv_artifact(
            name="insights-expiry",
            payload=ExpiryInsightsResponse.model_validate(expiry),
        )
    else:
        raise ValueError(f"unsupported export kind: {job.kind}")
    emit_outbox(
        session,
        tenant_id=tenant_id,
        event_type="insights.exported",
        aggregate_type="insights_async_job",
        aggregate_id=job.id,
        payload={
            "actor_user_id": str(user_id),
            "name": filename.removesuffix(".csv"),
            "rows": rows,
            "job_id": str(job.id),
            "kind": job.kind,
        },
    )
    return filename, "text/csv", body, rows


def _run_settings_export(session: Session, job: InsightsAsyncJob) -> tuple[str, str, str, int]:
    template = ExportConfigurationHandler(
        admin=SqlAlchemyInsightsAdminRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    ).handle(tenant_id=job.tenant_id, user_id=job.requested_by_user_id)
    payload = {
        "kind": "insights-configuration",
        "format_version": 1,
        "tenant_id": str(template.tenant_id) if template.tenant_id else None,
        "overrides": [
            {
                "key": row.key,
                "level": row.level,
                "subject": row.subject,
                "value": row.value,
                "expected_version": row.version,
            }
            for row in template.overrides
        ],
    }
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return "insights-settings.json", "application/json", body, len(template.overrides)


def _run_settings_import(session: Session, job: InsightsAsyncJob) -> tuple[str, str, str, int]:
    raw = job.params.get("overrides") or []
    file_tenant = job.params.get("tenant_id")
    applied = ImportConfigurationHandler(
        admin=SqlAlchemyInsightsAdminRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
    ).handle(
        tenant_id=job.tenant_id,
        user_id=job.requested_by_user_id,
        file_tenant_id=UUID(str(file_tenant)) if file_tenant else None,
        overrides=tuple(
            TemplateOverride(
                key=str(row["key"]),
                level=str(row["level"]),
                subject=str(row.get("subject") or ""),
                value=row["value"],
                expected_version=row.get("expected_version"),
            )
            for row in raw
        ),
    )
    body = json.dumps({"applied": applied}, separators=(",", ":"))
    return "insights-settings-import.json", "application/json", body, applied


def run_insights_async_job(*, session: Session, tenant_id: UUID, job_id: UUID) -> str:
    """Lease and finish one job. Returns the terminal status."""
    set_tenant_rls_context(session, tenant_id)
    job = session.execute(
        select(InsightsAsyncJob)
        .where(
            InsightsAsyncJob.tenant_id == tenant_id,
            InsightsAsyncJob.id == job_id,
            InsightsAsyncJob.status == "queued",
        )
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if job is None:
        session.rollback()
        return "missing"
    now = datetime.now(UTC)
    job.status = "running"
    job.started_at = now
    session.flush()
    try:
        if job.kind in _EXPORT_KINDS:
            filename, content_type, body, rows = _run_export(session, job)
        elif job.kind == "export_settings":
            filename, content_type, body, rows = _run_settings_export(session, job)
        elif job.kind == "import_settings":
            filename, content_type, body, rows = _run_settings_import(session, job)
        else:
            raise ValueError(f"unsupported kind: {job.kind}")
        job.filename = filename
        job.content_type = content_type
        job.artifact_text = body
        job.row_count = rows
        job.status = "succeeded"
        job.error_message = None
        job.finished_at = datetime.now(UTC)
        session.commit()
        logger.info(
            "insights async job succeeded tenant_id=%s job_id=%s kind=%s rows=%s",
            tenant_id,
            job_id,
            job.kind,
            rows,
        )
        return "succeeded"
    except Exception as exc:  # noqa: BLE001 — persist failure for the status API
        session.rollback()
        set_tenant_rls_context(session, tenant_id)
        job = session.get(InsightsAsyncJob, (tenant_id, job_id))
        if job is not None:
            job.status = "failed"
            job.error_message = str(exc)[:2000]
            job.finished_at = datetime.now(UTC)
            session.commit()
        logger.exception(
            "insights async job failed tenant_id=%s job_id=%s",
            tenant_id,
            job_id,
        )
        return "failed"
