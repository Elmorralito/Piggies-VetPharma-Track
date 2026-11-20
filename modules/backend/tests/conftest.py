"""Shared fixtures for PostgreSQL persistence tests."""

from __future__ import annotations

import os
from collections.abc import Iterator

# Colima cannot mount the host docker.sock into Ryuk; disable the reaper.
os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.presentation.api.auth_rate_limit import (
    reset_auth_rate_limits_for_tests,
)
from support.alembic_config import make_alembic_config, psycopg_url


@pytest.fixture(autouse=True)
def _clear_auth_rate_limits() -> Iterator[None]:
    """Auth throttle buckets are process-global; clear them so suite order cannot 429 logins."""
    reset_auth_rate_limits_for_tests()
    yield
    reset_auth_rate_limits_for_tests()


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer("postgres:16-alpine") as postgres:
        yield psycopg_url(postgres.get_connection_url())


@pytest.fixture(scope="session")
def migrated_engine(postgres_url: str) -> Iterator[Engine]:
    engine = create_engine(postgres_url, pool_pre_ping=True)
    cfg = make_alembic_config(postgres_url)
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = postgres_url
    try:
        command.upgrade(cfg, "head")
        yield engine
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        engine.dispose()


@pytest.fixture
def db_engine(migrated_engine: Engine) -> Iterator[Engine]:
    """Truncate tenant-owned tables between tests while keeping the schema."""
    with migrated_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE receipt_import_line_fragment, receipt_total_component, "
                "receipt_table_segment, receipt_page_artifact, receipt_invoice_segment, "
                "receipt_extraction_run, receipt_import, receipt_document_bundle, "
                "idempotency_record, outbox_event, "
                "read_model_stock_on_hand, projector_checkpoint, "
                "dose_limit_alert, vfd_expiry_alert, "
                "lot_expiry_alert, scheduled_job_run, stock_transfer, "
                "input_transaction, inventory_count_line, inventory_count, "
                "replenishment_request, stock_policy, "
                "purchase_request_line, purchase_request, "
                "purchase_order_line_receipt, inventory_lot, "
                "purchase_order_line_metadata_correction, purchase_order_metadata_correction, "
                "stock_transfer_metadata_correction, "
                "purchase_order_line, purchase_order, supplier, supplier_identifier_type, "
                "feed_batch, ration_line, ration, "
                "vfd, animal_group, "
                "uom_conversion, uom_unit, uom_type, medical_product, feed_ingredient, inventory_item, "
                "reference_product, bin, pen, barn, "
                "site, user_role, external_identity, role, app_user, tenant CASCADE"
            )
        )
    yield migrated_engine
