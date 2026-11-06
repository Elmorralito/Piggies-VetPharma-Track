"""Insights configuration tables: schema, constraints, tenant isolation, and the migrations."""

from __future__ import annotations

import os
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.domain.identity.permissions import BUILTIN_ROLE_PERMISSIONS
from piggies_vetpharma_track.domain.identity.roles import ROLE_DIRECTOR
from piggies_vetpharma_track.domain.insights import SCOPE_DIMENSIONS, SCOPE_MODES
from piggies_vetpharma_track.infrastructure.persistence.models import (
    ConfigurationOverride,
    InsightsSavedView,
    InsightsScopeRule,
    InsightsUserScope,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from support.alembic_config import make_alembic_config, psycopg_url


def _seed_tenant_with_user(engine: Engine, slug: str) -> tuple[uuid.UUID, uuid.UUID]:
    tenant_id, user_id = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :slug, :slug)"),
            {"id": tenant_id, "slug": slug},
        )
        conn.execute(
            text(
                "INSERT INTO app_user (tenant_id, id, email, admin_label, display_name,"
                " display_name_provisional, password_hash)"
                " VALUES (:t, :id, :email, 'U', 'U', false, 'x')"
            ),
            {"t": tenant_id, "id": user_id, "email": f"{slug}@example.test"},
        )
    return tenant_id, user_id


def _session(engine: Engine, tenant_id: uuid.UUID) -> Session:
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    set_tenant_rls_context(session, tenant_id)
    return session


def test_the_database_accepts_every_domain_value_and_rejects_unknown_ones(db_engine: Engine) -> None:
    tenant_id, user_id = _seed_tenant_with_user(db_engine, "ins-enums")
    assert {"inherit_grants", "tenant", "restricted"} == SCOPE_MODES
    with _session(db_engine, tenant_id) as session:
        for index, dimension in enumerate(sorted(SCOPE_DIMENSIONS)):
            session.add(InsightsScopeRule(tenant_id=tenant_id, user_id=user_id, dimension=dimension, value=f"v{index}"))
        session.flush()
        session.add(InsightsUserScope(tenant_id=tenant_id, user_id=user_id, mode=sorted(SCOPE_MODES)[0]))
        session.flush()
        session.rollback()

    for statement in (
        "INSERT INTO insights_scope_rule (tenant_id, user_id, dimension, value) VALUES (:t, :u, 'planet', 'x')",
        "INSERT INTO insights_user_scope (tenant_id, user_id, mode) VALUES (:t, :u, 'everything')",
        "INSERT INTO configuration_override (tenant_id, setting_key, scope_kind, scope_value, value)"
        " VALUES (:t, 'k', 'planet', 'x', '1'::jsonb)",
        "INSERT INTO insights_scope_rule (tenant_id, user_id, dimension, value) VALUES (:t, :u, 'site', '  ')",
    ):
        with pytest.raises(IntegrityError), db_engine.begin() as conn:
            conn.execute(text(statement), {"t": tenant_id, "u": user_id})


def test_uniqueness_and_tenant_foreign_keys_hold(db_engine: Engine) -> None:
    # An active override is unique, but a revoked one can be replaced.
    tenant_id, _ = _seed_tenant_with_user(db_engine, "ins-override")
    insert = (
        "INSERT INTO configuration_override (tenant_id, setting_key, scope_kind, scope_value, value, revoked_at)"
        " VALUES (:t, 'cover.min_days', 'item_class', 'feed', CAST(:v AS jsonb), {revoked})"
    )
    with db_engine.begin() as conn:
        conn.execute(text(insert.format(revoked="now()")), {"t": tenant_id, "v": "7"})
        conn.execute(text(insert.format(revoked="NULL")), {"t": tenant_id, "v": "14"})
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(text(insert.format(revoked="NULL")), {"t": tenant_id, "v": "21"})

    # A scope rule cannot point at another tenant's user.
    tenant_a, _ = _seed_tenant_with_user(db_engine, "ins-fk-a")
    _, user_b = _seed_tenant_with_user(db_engine, "ins-fk-b")
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO insights_scope_rule (tenant_id, user_id, dimension, value) VALUES (:t, :u, 'site', 'x')"),
            {"t": tenant_a, "u": user_b},
        )

    # Only one default saved view per owner and route.
    view_tenant, view_user = _seed_tenant_with_user(db_engine, "ins-views")

    def view(name: str, *, default: bool) -> InsightsSavedView:
        return InsightsSavedView(
            tenant_id=view_tenant, owner_user_id=view_user, name=name, route="/insights/stock", is_default=default
        )

    with _session(db_engine, view_tenant) as session:
        session.add_all([view("A", default=True), view("B", default=False)])
        session.commit()
        session.add(view("C", default=True))
        with pytest.raises(IntegrityError):
            session.commit()


def test_rows_are_invisible_to_another_tenant(db_engine: Engine) -> None:
    tenant_a, user_a = _seed_tenant_with_user(db_engine, "ins-rls-a")
    tenant_b, _ = _seed_tenant_with_user(db_engine, "ins-rls-b")
    with _session(db_engine, tenant_a) as session:
        session.add_all(
            [
                InsightsUserScope(tenant_id=tenant_a, user_id=user_a, mode="tenant"),
                InsightsScopeRule(tenant_id=tenant_a, user_id=user_a, dimension="site", value="x"),
                ConfigurationOverride(
                    tenant_id=tenant_a, setting_key="k", scope_kind="site", scope_value="x", value={"v": 1}
                ),
                InsightsSavedView(tenant_id=tenant_a, owner_user_id=user_a, name="N", route="/insights"),
            ]
        )
        session.commit()
        assert session.query(InsightsScopeRule).count() == 1
    with _session(db_engine, tenant_b) as session:
        for model in (InsightsUserScope, InsightsScopeRule, ConfigurationOverride, InsightsSavedView):
            assert session.query(model).count() == 0, model.__name__


def test_the_migrations_seed_the_director_allow_tenant_values_and_are_reversible() -> None:
    tenant_level = (
        "INSERT INTO configuration_override (tenant_id, setting_key, scope_kind, scope_value, value)"
        " VALUES (:t, 'cover_max_days', :kind, :subject, '120'::jsonb)"
    )

    def director_of(engine: Engine, tenant_id: uuid.UUID) -> tuple[tuple[object, ...], set[str]]:
        with engine.connect() as conn:
            role = conn.execute(
                text("SELECT code, name, is_system FROM role WHERE tenant_id = :t AND code = :c"),
                {"t": tenant_id, "c": ROLE_DIRECTOR},
            ).one()
            stored = {
                row[0]
                for row in conn.execute(
                    text(
                        "SELECT permission_code FROM role_permission rp JOIN role r"
                        " ON r.tenant_id = rp.tenant_id AND r.id = rp.role_id"
                        " WHERE r.tenant_id = :t AND r.code = :c"
                    ),
                    {"t": tenant_id, "c": ROLE_DIRECTOR},
                )
            }
        return tuple(role), stored

    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "0081_entity_custom_code")
            tenant_id = uuid.uuid4()
            with engine.begin() as conn:
                conn.execute(
                    text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'T', 'old-tenant')"), {"id": tenant_id}
                )

            # An existing tenant gains the director role, with the director bundle.
            command.upgrade(cfg, "0083_director_role")
            assert director_of(engine, tenant_id) == (
                (ROLE_DIRECTOR, "Director", True),
                BUILTIN_ROLE_PERMISSIONS[ROLE_DIRECTOR],
            )
            with pytest.raises(IntegrityError), engine.begin() as conn:  # no tenant-level value yet
                conn.execute(text(tenant_level), {"t": tenant_id, "kind": "tenant", "subject": "tenant"})

            command.upgrade(cfg, "head")
            with engine.begin() as conn:
                conn.execute(text(tenant_level), {"t": tenant_id, "kind": "tenant", "subject": "tenant"})
                conn.execute(text(tenant_level), {"t": tenant_id, "kind": "site", "subject": "x"})
            with pytest.raises(IntegrityError), engine.begin() as conn:  # still unique while active
                conn.execute(text(tenant_level), {"t": tenant_id, "kind": "tenant", "subject": "tenant"})

            command.downgrade(cfg, "0083_director_role")
            with engine.connect() as conn:
                kinds = conn.execute(text("SELECT scope_kind FROM configuration_override")).scalars().all()
            assert kinds == ["site"]  # the tenant-level value went with the downgrade

            command.downgrade(cfg, "0081_entity_custom_code")
            with engine.connect() as conn:
                assert conn.execute(text("SELECT count(*) FROM role WHERE code = 'director'")).scalar_one() == 0
                assert conn.execute(text("SELECT to_regclass('public.insights_scope_rule')")).scalar_one() is None
            command.upgrade(cfg, "head")
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
