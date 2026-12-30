"""FastAPI application factory, built on the platform web layer (``papita.web``)."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
from papita.core.settings import Environment
from papita.web.app import create_app as create_platform_app
from papita.web.health import HealthRegistry
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track import __version__
from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.observability.logging_filter import (
    configure_service_logging,
)
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.presentation.api.auth_rate_limit import configure_redis_rate_limiter
from piggies_vetpharma_track.presentation.api.deps import get_session_store
from piggies_vetpharma_track.presentation.api.errors import register_exception_handlers
from piggies_vetpharma_track.presentation.api.routers.access_requests import (
    admin_router as admin_access_requests_router,
)
from piggies_vetpharma_track.presentation.api.routers.access_requests import (
    auth_router as tenant_access_requests_auth_router,
)
from piggies_vetpharma_track.presentation.api.routers.admin_supplier_identifier_types import (
    router as admin_supplier_identifier_types_router,
)
from piggies_vetpharma_track.presentation.api.routers.admin_uom import (
    public_units_router as uom_units_router,
)
from piggies_vetpharma_track.presentation.api.routers.admin_uom import (
    router as admin_uom_router,
)
from piggies_vetpharma_track.presentation.api.routers.admin_users import (
    router as admin_users_router,
)
from piggies_vetpharma_track.presentation.api.routers.api_access_tokens import (
    admin_router as admin_api_tokens_router,
)
from piggies_vetpharma_track.presentation.api.routers.api_access_tokens import (
    router as api_tokens_router,
)
from piggies_vetpharma_track.presentation.api.routers.auth import router as auth_router
from piggies_vetpharma_track.presentation.api.routers.authorization import (
    router as authorization_router,
)
from piggies_vetpharma_track.presentation.api.routers.catalog import router as catalog_router
from piggies_vetpharma_track.presentation.api.routers.compliance import router as compliance_router
from piggies_vetpharma_track.presentation.api.routers.consumption_tracking import (
    router as consumption_tracking_router,
)
from piggies_vetpharma_track.presentation.api.routers.counts import router as counts_router
from piggies_vetpharma_track.presentation.api.routers.custom_codes import router as custom_codes_router
from piggies_vetpharma_track.presentation.api.routers.feed_mill import router as feed_mill_router
from piggies_vetpharma_track.presentation.api.routers.feed_storage import router as feed_storage_router
from piggies_vetpharma_track.presentation.api.routers.health import router as health_router
from piggies_vetpharma_track.presentation.api.routers.insights import router as insights_router
from piggies_vetpharma_track.presentation.api.routers.insights_admin import router as insights_admin_router
from piggies_vetpharma_track.presentation.api.routers.insights_jobs import router as insights_jobs_router
from piggies_vetpharma_track.presentation.api.routers.insights_phase7 import router as insights_phase7_router
from piggies_vetpharma_track.presentation.api.routers.ledger import router as ledger_router
from piggies_vetpharma_track.presentation.api.routers.locations import router as locations_router
from piggies_vetpharma_track.presentation.api.routers.procurement import (
    router as procurement_router,
)
from piggies_vetpharma_track.presentation.api.routers.production_stages import (
    public_router as production_stages_public_router,
)
from piggies_vetpharma_track.presentation.api.routers.production_stages import (
    router as admin_production_stages_router,
)
from piggies_vetpharma_track.presentation.api.routers.purchase_order_attachments import (
    router as purchase_order_attachments_router,
)
from piggies_vetpharma_track.presentation.api.routers.purchase_requests import (
    router as purchase_requests_router,
)
from piggies_vetpharma_track.presentation.api.routers.receipt_imports import (
    router as receipt_imports_router,
)
from piggies_vetpharma_track.presentation.api.routers.replenishment import (
    router as replenishment_router,
)
from piggies_vetpharma_track.presentation.api.routers.search import router as search_router
from piggies_vetpharma_track.presentation.api.routers.stock import router as stock_router
from piggies_vetpharma_track.presentation.api.routers.tenant_settings import (
    router as tenant_settings_router,
)
from piggies_vetpharma_track.presentation.api.routers.transfers import router as transfers_router

# NFR-5.4: versioned public contract base path.
API_V1_PREFIX = "/api/v1"
# Domain routers are mounted under this prefix by the platform factory.
API_PREFIX = "/api"
OPENAPI_PATH = "/openapi.json"
_API_DESCRIPTION = "Multi-tenant veterinary and farm-supply inventory API"
# Probe paths are served by the platform health router, which hides them from the schema by default.
_HEALTH_PROBE_PATHS = frozenset({"/health/live", "/health/ready"})

# Order matters only for documentation readability; paths come from each router's own prefix.
_API_ROUTERS: tuple[APIRouter, ...] = (
    auth_router,
    tenant_access_requests_auth_router,
    authorization_router,
    api_tokens_router,
    admin_api_tokens_router,
    admin_users_router,
    admin_access_requests_router,
    admin_uom_router,
    admin_supplier_identifier_types_router,
    admin_production_stages_router,
    production_stages_public_router,
    uom_units_router,
    tenant_settings_router,
    catalog_router,
    custom_codes_router,
    locations_router,
    stock_router,
    compliance_router,
    feed_mill_router,
    feed_storage_router,
    transfers_router,
    counts_router,
    consumption_tracking_router,
    insights_router,
    insights_admin_router,
    insights_phase7_router,
    insights_jobs_router,
    replenishment_router,
    procurement_router,
    receipt_imports_router,
    purchase_order_attachments_router,
    purchase_requests_router,
    ledger_router,
    search_router,
)


def _build_health(settings: Settings, session_factory: sessionmaker[Session]) -> HealthRegistry:
    """Readiness checks: PostgreSQL always, Redis only when the session store enforces it."""
    registry = HealthRegistry()

    def _postgres() -> None:
        with session_factory() as session:
            session.execute(text("SELECT 1"))

    registry.add("postgres", _postgres, timeout=5.0)

    store = get_session_store(settings)
    if store.is_enforcing():

        def _redis() -> None:
            if not store.ping():
                raise RuntimeError("redis ping failed")

        registry.add("redis", _redis, timeout=2.0)
    return registry


def _expose_probes_in_schema(app: FastAPI) -> None:
    """Keep the probe paths in the OpenAPI contract (the framework hides them by default).

    FastAPI keeps an included router as a wrapper, and the framework builds the probe routes
    inside an ``include_in_schema=False`` router. The flag is cleared on those child routes.
    """
    for wrapper in app.routes:
        original = getattr(wrapper, "original_router", None)
        if original is None:
            continue
        for route in original.routes:
            if isinstance(route, APIRoute) and route.path in _HEALTH_PROBE_PATHS:
                route.include_in_schema = True


_DEV_DOCS_ENVIRONMENTS = frozenset({Environment.LOCAL, Environment.CI})


def _mount_root_docs(app: FastAPI, *, environment: Environment) -> None:
    """Serve OpenAPI at root (proxied by the session-gated BFF); HTML docs only in local/CI."""

    @app.get("/openapi.json", include_in_schema=False)
    def openapi_document() -> JSONResponse:
        return JSONResponse(app.openapi())

    if environment not in _DEV_DOCS_ENVIRONMENTS:
        return

    @app.get("/docs", include_in_schema=False)
    def swagger_ui() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=OPENAPI_PATH,
            title=f"{app.title} - Swagger UI",
            oauth2_redirect_url="/docs/oauth2-redirect",
        )

    @app.get("/docs/oauth2-redirect", include_in_schema=False)
    def swagger_ui_redirect() -> HTMLResponse:
        return get_swagger_ui_oauth2_redirect_html()

    @app.get("/redoc", include_in_schema=False)
    def redoc() -> HTMLResponse:
        return get_redoc_html(openapi_url=OPENAPI_PATH, title=f"{app.title} - ReDoc")


def create_app(
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> FastAPI:
    """Build the API app on the platform web layer, with the owned routers and error table.

    Tests may inject settings, engine, and session_factory to avoid process env.
    """
    resolved_settings = settings or get_settings()
    configure_service_logging(resolved_settings)
    configure_redis_rate_limiter(resolved_settings.redis_url, environment=resolved_settings.environment)
    resolved_engine = engine or build_sync_engine(resolved_settings)
    resolved_factory = session_factory or build_session_factory(resolved_engine)

    app = create_platform_app(
        resolved_settings,
        routers=_API_ROUTERS,
        api_prefix=API_PREFIX,
        health=_build_health(resolved_settings, resolved_factory),
        metrics="off",
        title="Piggies VetPharma Track",
        version=__version__,
    )
    app.state.engine = resolved_engine
    app.state.session_factory = resolved_factory
    app.description = _API_DESCRIPTION

    # Installed after the platform handlers, so these take precedence for the same exception types.
    register_exception_handlers(app)
    _mount_root_docs(app, environment=resolved_settings.environment)
    _expose_probes_in_schema(app)
    app.include_router(health_router)

    return app
