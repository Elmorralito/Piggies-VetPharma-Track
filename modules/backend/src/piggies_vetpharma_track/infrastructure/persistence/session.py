"""Database session helpers for the sync SQLAlchemy engine used by auth."""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID

from papita.data.tenancy import TenancyConfig, TenantSessionFactory, bind_tenant
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings

# Same GUC and NOBYPASSRLS role the migrations already install. Call sites keep
# set_tenant_rls_context; the SQL is the framework helper.
_TENANCY = TenancyConfig(app_role="piggies_app", setting_name="app.tenant_id")


def build_sync_engine(settings: Settings) -> Engine:
    """Create a sync engine from DATABASE_URL (asyncpg URLs are rewritten)."""
    url = settings.database_url
    if url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def build_tenant_session_factory(session_factory: sessionmaker[Session]) -> TenantSessionFactory:
    """Framework tenant sessions with the app RLS role and ``app.tenant_id`` GUC."""
    return TenantSessionFactory(session_factory, _TENANCY)


def set_tenant_rls_context(session: Session, tenant_id: UUID) -> None:
    """Bind the session to one tenant for PostgreSQL RLS (NFR-4.1).

    Switches to ``piggies_app`` (NOBYPASSRLS) so policies apply even when the
    login role is a superuser, then sets ``app.tenant_id`` for the transaction.
    """
    bind_tenant(session.connection(), tenant_id, _TENANCY)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a session and always close it."""
    session = factory()
    try:
        yield session
    finally:
        session.close()
