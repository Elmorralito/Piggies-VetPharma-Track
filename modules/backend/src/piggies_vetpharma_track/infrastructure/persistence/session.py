"""Database session helpers for the sync SQLAlchemy engine used by auth."""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings


def build_sync_engine(settings: Settings) -> Engine:
    """Create a sync engine from DATABASE_URL (asyncpg URLs are rewritten)."""
    url = settings.database_url
    if url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def set_tenant_rls_context(session: Session, tenant_id: UUID) -> None:
    """Bind the session to one tenant for PostgreSQL RLS (NFR-4.1).

    Switches to ``piggies_app`` (NOBYPASSRLS) so policies apply even when the
    login role is a superuser, then sets ``app.tenant_id`` for the transaction.
    """
    session.execute(text("SET LOCAL ROLE piggies_app"))
    session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a session and always close it."""
    session = factory()
    try:
        yield session
    finally:
        session.close()
