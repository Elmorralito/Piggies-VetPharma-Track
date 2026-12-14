"""Liveness, readiness, and SLI snapshot endpoints (NFR-3.1 / NFR-6.x)."""

from __future__ import annotations

import importlib.metadata
import os
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.resolve_auth_context import (
    ResolveAuthContextHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.infrastructure.observability.metrics import get_platform_metrics
from piggies_vetpharma_track.infrastructure.workers.stock_projector import outbox_lag_seconds
from piggies_vetpharma_track.presentation.api.deps import (
    get_resolve_auth_context_handler,
    get_session_factory,
)

router = APIRouter(tags=["health"])
_bearer_scheme = HTTPBearer(auto_error=False)


def get_optional_auth_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    handler: Annotated[ResolveAuthContextHandler, Depends(get_resolve_auth_context_handler)],
) -> AuthContext | None:
    """Return AuthContext when a valid bearer token is present; else None.

    Missing credentials stay anonymous (public liveness/summary). Invalid tokens
    still raise from the resolver so misconfiguration is visible.
    """
    if credentials is None or not credentials.credentials:
        return None
    return handler.handle(credentials.credentials)


def _package_version(package: str) -> str | None:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return None


@router.get("/health")
def health_summary(
    request: Request,
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    context: Annotated[AuthContext | None, Depends(get_optional_auth_context)],
) -> dict[str, Any]:
    """Composite health. Public response omits SLI metrics; auth unlocks details."""
    raw_release = os.environ.get("RELEASE_TAG", "").strip()
    release = "" if raw_release.lower() == "latest" else raw_release
    orchestrator_version = os.environ.get("ORCHESTRATOR_VERSION", "").strip() or _package_version("hatchet-sdk")
    base: dict[str, Any] = {
        "status": "ok",
        "service": request.app.title,
        "version": request.app.version,
        "release": release or None,
        "orchestrator_version": orchestrator_version or None,
    }
    if context is None:
        return base

    metrics = get_platform_metrics()
    lag_samples: list[float] = []
    session = session_factory()
    try:
        from sqlalchemy import select

        from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

        tenant_ids = list(session.execute(select(Tenant.id).where(Tenant.is_active.is_(True)).limit(20)).scalars())
        for tenant_id in tenant_ids:
            lag_samples.append(outbox_lag_seconds(session, tenant_id=tenant_id))
    finally:
        session.close()

    max_lag = max(lag_samples) if lag_samples else 0.0
    metrics.set_gauge(name="outbox_lag_seconds_max", value=max_lag)
    return {
        **base,
        "sli": {
            "outbox_lag_seconds_max": max_lag,
            "metrics": metrics.snapshot(),
        },
        "slo_doc": "docs/slo.md",
    }
