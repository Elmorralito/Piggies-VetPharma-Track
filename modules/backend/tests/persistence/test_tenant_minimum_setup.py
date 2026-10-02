"""Tenant minimum setup: known roles + standard UoM."""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.use_cases.bootstrap_tenant import (
    EnsureTenantMinimumSetupCommand,
    EnsureTenantMinimumSetupHandler,
)
from piggies_vetpharma_track.domain.identity.roles import KNOWN_ROLE_CODES
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_bootstrap import (
    SqlAlchemyTenantBootstrapRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork


def test_ensure_tenant_minimum_setup_seeds_roles_and_uom(db_engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    slug = f"boot-{tenant_id.hex[:8]}"
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        result = EnsureTenantMinimumSetupHandler(
            bootstrap=SqlAlchemyTenantBootstrapRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(EnsureTenantMinimumSetupCommand(tenant_id=tenant_id))
    finally:
        session.close()

    assert set(result.roles_created) == set(KNOWN_ROLE_CODES)
    assert result.uom_types_ensured == 4
    assert result.uom_units_ensured == 8

    with db_engine.connect() as conn:
        role_codes = {
            row[0]
            for row in conn.execute(
                text("SELECT code FROM role WHERE tenant_id = :t"),
                {"t": tenant_id},
            )
        }
        unit_codes = {
            row[0]
            for row in conn.execute(
                text("SELECT code FROM uom_unit WHERE tenant_id = :t"),
                {"t": tenant_id},
            )
        }
    assert role_codes == set(KNOWN_ROLE_CODES)
    assert {"kg", "g", "mg", "L", "ml", "ea", "dose", "doses"} <= unit_codes


def test_ensure_tenant_minimum_setup_is_idempotent(db_engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    slug = f"boot2-{tenant_id.hex[:8]}"
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        handler = EnsureTenantMinimumSetupHandler(
            bootstrap=SqlAlchemyTenantBootstrapRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        handler.handle(EnsureTenantMinimumSetupCommand(tenant_id=tenant_id))
        second = handler.handle(EnsureTenantMinimumSetupCommand(tenant_id=tenant_id))
    finally:
        session.close()

    assert second.roles_created == ()
    assert second.uom_types_ensured == 0
    assert second.uom_units_ensured == 0
