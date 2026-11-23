"""FastAPI application factory."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track import __version__
from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.observability.correlation_middleware import (
    CorrelationMiddleware,
)
from piggies_vetpharma_track.infrastructure.observability.logging_filter import (
    install_observability_logging_filters,
)
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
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


def create_app(
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> FastAPI:
    """Build the API app with owned JWT authentication wired in.

    Tests may inject settings, engine, and session_factory to avoid process env.
    """
    resolved_settings = settings or get_settings()
    install_observability_logging_filters()
    resolved_engine = engine or build_sync_engine(resolved_settings)
    resolved_factory = session_factory or build_session_factory(resolved_engine)

    app = FastAPI(
        title="Piggies VetPharma Track",
        version=__version__,
        description="Multi-tenant veterinary and farm-supply inventory API",
    )
    app.state.settings = resolved_settings
    app.state.engine = resolved_engine
    app.state.session_factory = resolved_factory

    app.add_middleware(CorrelationMiddleware)
    register_exception_handlers(app)
    app.include_router(health_router)

    # Remount domain routers under /api so existing /v1/* prefixes become /api/v1/*.
    api = APIRouter(prefix="/api")
    api.include_router(auth_router)
    api.include_router(tenant_access_requests_auth_router)
    api.include_router(authorization_router)
    api.include_router(api_tokens_router)
    api.include_router(admin_api_tokens_router)
    api.include_router(admin_users_router)
    api.include_router(admin_access_requests_router)
    api.include_router(admin_uom_router)
    api.include_router(admin_supplier_identifier_types_router)
    api.include_router(admin_production_stages_router)
    api.include_router(production_stages_public_router)
    api.include_router(uom_units_router)
    api.include_router(tenant_settings_router)
    api.include_router(catalog_router)
    api.include_router(custom_codes_router)
    api.include_router(locations_router)
    api.include_router(stock_router)
    api.include_router(compliance_router)
    api.include_router(feed_mill_router)
    api.include_router(feed_storage_router)
    api.include_router(transfers_router)
    api.include_router(counts_router)
    api.include_router(consumption_tracking_router)
    api.include_router(insights_router)
    api.include_router(insights_admin_router)
    api.include_router(insights_phase7_router)
    api.include_router(insights_jobs_router)
    api.include_router(replenishment_router)
    api.include_router(procurement_router)
    api.include_router(receipt_imports_router)
    api.include_router(purchase_order_attachments_router)
    api.include_router(purchase_requests_router)
    api.include_router(ledger_router)
    api.include_router(search_router)
    app.include_router(api)
    return app
