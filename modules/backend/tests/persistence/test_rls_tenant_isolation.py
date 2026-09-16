"""NFR-4.1 — PostgreSQL RLS fail-closed cross-tenant reads."""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context


def _seed_two_tenants(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()
    site_a = uuid.uuid4()
    with engine.begin() as conn:
        for tid, slug in ((tenant_a, "tenant-a"), (tenant_b, "tenant-b")):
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


def test_rls_hides_cross_tenant_rows_when_guc_bound(db_engine: Engine) -> None:
    tenant_a, tenant_b, site_a = _seed_two_tenants(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        set_tenant_rls_context(session, tenant_b)
        visible = session.execute(text("SELECT id FROM site")).scalars().all()
        assert site_a not in visible
        assert (
            session.execute(
                text("SELECT count(*) FROM site WHERE id = :id"),
                {"id": site_a},
            ).scalar_one()
            == 0
        )

        # New transaction so SET LOCAL ROLE / GUC can be rebound.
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


def test_rls_unset_guc_with_app_role_sees_no_tenant_rows(db_engine: Engine) -> None:
    _seed_two_tenants(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        session.execute(text("SET LOCAL ROLE piggies_app"))
        session.execute(text("SELECT set_config('app.tenant_id', '', true)"))
        assert session.execute(text("SELECT count(*) FROM site")).scalar_one() == 0
        assert session.execute(text("SELECT count(*) FROM app_user")).scalar_one() == 0
    finally:
        session.close()
