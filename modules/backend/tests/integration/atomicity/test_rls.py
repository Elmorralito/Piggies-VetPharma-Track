"""NFR-5.3 — RLS atomicity against real PostgreSQL."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context

pytestmark = pytest.mark.atomicity


def _seed_two_tenants(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()
    site_a = uuid.uuid4()
    with engine.begin() as conn:
        for tid, slug in ((tenant_a, "atom-a"), (tenant_b, "atom-b")):
            conn.execute(
                text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
                {"id": tid, "name": slug, "slug": slug},
            )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S1', 'Site')"),
            {"t": tenant_a, "id": site_a},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S1', 'Site')"),
            {"t": tenant_b, "id": uuid.uuid4()},
        )
    return tenant_a, tenant_b, site_a


def test_atomicity_rls_hides_cross_tenant_rows(db_engine: Engine) -> None:
    tenant_a, tenant_b, site_a = _seed_two_tenants(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        set_tenant_rls_context(session, tenant_b)
        assert site_a not in session.execute(text("SELECT id FROM site")).scalars().all()
        session.rollback()
        set_tenant_rls_context(session, tenant_a)
        assert (
            session.execute(
                text("SELECT id FROM site WHERE id = :id"),
                {"id": site_a},
            ).scalar_one()
            == site_a
        )
    finally:
        session.close()
