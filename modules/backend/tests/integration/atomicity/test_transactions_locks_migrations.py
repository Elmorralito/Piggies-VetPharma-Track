"""NFR-5.3 — migrations, constraints, transactions, and SKIP LOCKED."""

from __future__ import annotations

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.application.ports.outbox import OutboxAppendRequest
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import OUTBOX_STATUS_PENDING
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import (
    SqlAlchemyOutboxWriter,
)
from piggies_vetpharma_track.infrastructure.workers.outbox_relay import _claim_pending
from support.alembic_config import make_alembic_config, psycopg_url

pytestmark = pytest.mark.atomicity


def test_atomicity_migrations_upgrade_to_head() -> None:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        cfg = make_alembic_config(url)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(cfg, "head")
            with engine.connect() as conn:
                version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                names = {
                    row[0]
                    for row in conn.execute(
                        text("SELECT column_name FROM information_schema.columns WHERE table_name = 'outbox_event'")
                    )
                }
                tenant_columns = {
                    row[0]
                    for row in conn.execute(
                        text("SELECT column_name FROM information_schema.columns WHERE table_name = 'tenant'")
                    )
                }
            heads = ScriptDirectory.from_config(cfg).get_heads()
            assert len(heads) == 1
            assert version == heads[0]
            assert "idempotency_key" in names
            assert "correlation_id" in names
            assert "default_locale" in tenant_columns
            assert "fefo_consume_enabled" in tenant_columns
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()


def test_atomicity_unique_constraint_rejects_duplicate_tenant_slug(db_engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'A', 'atom-slug')"),
            {"id": tenant_id},
        )
    with pytest.raises(IntegrityError), db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'B', 'atom-slug')"),
            {"id": uuid.uuid4()},
        )


def test_atomicity_outbox_row_shares_transaction_with_domain_write(db_engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    aggregate_id = uuid.uuid4()
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        session.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'Outbox', :slug)"),
            {"id": tenant_id, "slug": f"atom-outbox-{tenant_id.hex[:8]}"},
        )
        SqlAlchemyOutboxWriter(session).append(
            tenant_id=tenant_id,
            request=OutboxAppendRequest(
                event_type="atomicity.probe",
                aggregate_type="probe",
                aggregate_id=aggregate_id,
                payload={"ok": True},
                correlation_id=uuid.uuid4(),
                idempotency_key="atom-key-1",
            ),
        )
        session.rollback()
        remaining = session.execute(
            text("SELECT count(*) FROM outbox_event WHERE tenant_id = :t"),
            {"t": tenant_id},
        ).scalar_one()
        assert remaining == 0
    finally:
        session.close()


def test_atomicity_outbox_skip_locked_claims_are_exclusive(db_engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'Lock', :slug)"),
            {"id": tenant_id, "slug": f"atom-lock-{tenant_id.hex[:8]}"},
        )
        for _ in range(3):
            conn.execute(
                text(
                    """
                    INSERT INTO outbox_event (
                        tenant_id, id, event_type, aggregate_type, aggregate_id,
                        payload, publish_status, attempt_count
                    ) VALUES (
                        :t, :id, 'atom.lock', 'probe', :agg, '{}'::jsonb, :status, 0
                    )
                    """
                ),
                {
                    "t": tenant_id,
                    "id": uuid.uuid4(),
                    "agg": uuid.uuid4(),
                    "status": OUTBOX_STATUS_PENDING,
                },
            )

    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)

    def claim_one() -> int:
        session = factory()
        try:
            rows = _claim_pending(session, tenant_id=tenant_id, limit=2)
            session.execute(text("SELECT pg_sleep(0.2)"))
            count = len(rows)
            session.commit()
            return count
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = list(pool.map(lambda _: claim_one(), range(2)))
    assert sum(claimed) == 3
    assert all(count > 0 for count in claimed)
