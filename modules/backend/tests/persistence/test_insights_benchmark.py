"""Insights read latency at representative scale (strategy §10). Phase 2 cannot merge with a red target.

Fixture: 5 sites x 4 barns x 50 bins, 300 items, 20 suppliers, 5,000 purchase-order lines,
20,000 lots, and 500,000 ledger legs over 24 months, built with ``generate_series`` in its own
Postgres container so other tests cannot skew the timings. Each read runs through the HTTP API
(auth, scope, settings, SQL, and JSON) 50 times after a warm-up; the p95 must beat its target.

Opt in with ``INSIGHTS_BENCHMARK=1``: building the fixture takes about a minute.
"""

# pylint: disable=redefined-outer-name
from __future__ import annotations

import cProfile
import io
import json
import os
import pstats
import re
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from piggies_vetpharma_track.domain.insights import FactFilter
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import SqlAlchemyInsightsQuery
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_query import (
    InMemoryQueryLatencyRecorder,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.alembic_config import make_alembic_config, psycopg_url
from support.http_headers import bearer_headers
from support.password_session import access_token

pytestmark = pytest.mark.skipif(
    os.environ.get("INSIGHTS_BENCHMARK") != "1",
    reason="set INSIGHTS_BENCHMARK=1 to run the Insights benchmark",
)

SLUG = "bench"
EMAIL = f"admin@{SLUG}.test"
PASSWORD = "s3cret-password"
ITERATIONS = int(os.environ.get("INSIGHTS_BENCHMARK_ITERATIONS", "50"))
# Comma-separated fragments. Empty runs every read; otherwise a read runs when its name contains one.
ONLY = tuple(part for part in os.environ.get("INSIGHTS_BENCHMARK_ONLY", "").split(",") if part)
MAX_PAYLOAD_BYTES = 300_000

# Each step is one INSERT ... SELECT. Ids are md5-derived so later steps can refer to earlier rows.
_FIXTURE = (
    "INSERT INTO site (tenant_id, id, code, name, timezone) "
    "SELECT :t, md5('site' || s)::uuid, 'S' || s, 'Site ' || s, "
    "(ARRAY['UTC', 'America/Bogota', 'America/Mexico_City', 'America/Lima', 'UTC'])[s + 1] "
    "FROM generate_series(0, 4) s",
    "INSERT INTO barn (tenant_id, id, site_id, code, name) "
    "SELECT :t, md5('barn' || b)::uuid, md5('site' || (b / 4))::uuid, 'B' || b, 'Barn ' || b "
    "FROM generate_series(0, 19) b",
    "INSERT INTO pen (tenant_id, id, barn_id, code, name) "
    "SELECT :t, md5('pen' || b)::uuid, md5('barn' || b)::uuid, 'P' || b, 'Pen ' || b FROM generate_series(0, 19) b",
    "INSERT INTO bin (tenant_id, id, pen_id, code, name) "
    "SELECT :t, md5('bin' || n)::uuid, md5('pen' || (n / 50))::uuid, 'BIN' || n, 'Bin ' || n "
    "FROM generate_series(0, 999) n",
    "INSERT INTO supplier (tenant_id, id, code, name, is_active) "
    "SELECT :t, md5('sup' || s)::uuid, 'SUP' || s, 'Supplier ' || s, true FROM generate_series(0, 19) s",
    "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom, is_active) "
    "SELECT :t, md5('item' || i)::uuid, 'IT' || i, 'Item ' || i, "
    "CASE WHEN i % 3 = 0 THEN 'feed_ingredient' ELSE 'supply' END, 'ea', true FROM generate_series(0, 299) i",
    "INSERT INTO feed_ingredient (tenant_id, id, item_class) "
    "SELECT :t, md5('item' || i)::uuid, 'feed_ingredient' FROM generate_series(0, 299) i WHERE i % 3 = 0",
    # One line per order. Line L buys item L % 300 for site (L / 300) % 5 from supplier L % 20.
    "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number, confirmed_at) "
    "SELECT :t, md5('po' || l)::uuid, md5('sup' || (l % 20))::uuid, md5('site' || ((l / 300) % 5))::uuid, "
    "'PO-' || l, :now - make_interval(days => 730 - (l % 700)) FROM generate_series(0, 4999) l",
    "INSERT INTO purchase_order_line (tenant_id, id, purchase_order_id, line_number, item_id, qty_ordered, "
    "qty_uom, unit_cost, currency) "
    "SELECT :t, md5('line' || l)::uuid, md5('po' || l)::uuid, 1, md5('item' || (l % 300))::uuid, 1000, 'ea', "
    "5 + (l % 40), CASE WHEN l % 10 = 0 THEN 'COP' ELSE 'USD' END FROM generate_series(0, 4999) l",
    # Four lots per line, each in a bin of the line's site.
    "INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, purchase_order_line_id, lot_code, expiry_date, "
    "received_at) "
    "SELECT :t, md5('lot' || j)::uuid, md5('item' || ((j / 4) % 300))::uuid, "
    "md5('bin' || (((j / 4) / 300) % 5 * 200 + (j * 7) % 200))::uuid, md5('line' || (j / 4))::uuid, 'LOT-' || j, "
    "CASE WHEN j % 3 = 0 THEN NULL "
    "ELSE (:now - make_interval(days => 728 - ((j / 4) % 700)))::date + 90 + j % 400 END, "
    ":now - make_interval(days => 729 - ((j / 4) % 700), hours => j % 4) FROM generate_series(0, 19999) j",
    "INSERT INTO purchase_order_line_receipt (tenant_id, id, purchase_order_line_id, inventory_lot_id, quantity, "
    "qty_uom, unit_cost, currency, received_at) "
    "SELECT :t, md5('rcpt' || j)::uuid, md5('line' || (j / 4))::uuid, md5('lot' || j)::uuid, 250, 'ea', "
    "(5 + ((j / 4) % 40)) * (1 + ((j % 5) - 2) * 0.01), CASE WHEN (j / 4) % 10 = 0 THEN 'COP' ELSE 'USD' END, "
    "lot.received_at FROM generate_series(0, 19999) j "
    "JOIN inventory_lot lot ON lot.tenant_id = :t AND lot.id = md5('lot' || j)::uuid",
    "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, quantity_uom, "
    "unit_cost, currency, occurred_at, purchase_order_line_receipt_id) "
    "SELECT :t, md5('leg-r' || j)::uuid, lot.item_id, lot.bin_id, lot.id, 'receipt', 250, 'ea', r.unit_cost, "
    "r.currency, lot.received_at, r.id FROM generate_series(0, 19999) j "
    "JOIN inventory_lot lot ON lot.tenant_id = :t AND lot.id = md5('lot' || j)::uuid "
    "JOIN purchase_order_line_receipt r ON r.tenant_id = :t AND r.id = md5('rcpt' || j)::uuid",
    # 24 outbound legs per lot, one a day after receipt; every twelfth is waste.
    "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, quantity_uom, "
    "occurred_at, reason_code) "
    "SELECT :t, gen_random_uuid(), lot.item_id, lot.bin_id, lot.id, "
    "CASE WHEN k % 12 = 0 THEN 'waste' ELSE 'consumption' END, CASE WHEN k % 12 = 0 THEN -2 ELSE -8 END, 'ea', "
    "lot.received_at + make_interval(days => k), CASE WHEN k % 12 = 0 THEN 'spill' END "
    "FROM inventory_lot lot CROSS JOIN generate_series(1, 24) k WHERE lot.tenant_id = :t",
)


@pytest.fixture(scope="module")
def bench_engine() -> Iterator[Engine]:
    with PostgresContainer("postgres:16-alpine") as postgres:
        url = psycopg_url(postgres.get_connection_url())
        engine = create_engine(url, pool_pre_ping=True)
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        try:
            command.upgrade(make_alembic_config(url), "head")
            yield engine
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()


@pytest.fixture(scope="module")
def tenant(bench_engine: Engine) -> uuid.UUID:
    tenant_id, role, user = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    now = datetime.now(tz=UTC)
    with bench_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:i, :s, :s, true)"),
            {"i": tenant_id, "s": SLUG},
        )
        for statement in _FIXTURE:
            conn.execute(text(statement), {"t": tenant_id, "now": now})
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :r, 'tenant_admin', 'tenant_admin')"),
            {"t": tenant_id, "r": role},
        )
        conn.execute(
            text(
                "INSERT INTO app_user (tenant_id, id, email, admin_label, display_name, display_name_provisional, "
                "password_hash) VALUES (:t, :u, :e, :e, :e, false, :h)"
            ),
            {"t": tenant_id, "u": user, "e": EMAIL, "h": Argon2PasswordHasher().hash(PASSWORD)},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": user, "r": role, "s": _md5_uuid(bench_engine, "site0")},
        )
        assert conn.execute(text("SELECT count(*) FROM input_transaction")).scalar_one() == 500_000
    with bench_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("VACUUM ANALYZE"))  # as autovacuum would; index-only scans need the visibility map
        conn.execute(text("CHECKPOINT"))  # flush the load now, so a timed read is not stalled by it
    return tenant_id


def _md5_uuid(engine: Engine, seed: str) -> uuid.UUID:
    with engine.connect() as conn:
        return conn.execute(text("SELECT md5(:s)::uuid"), {"s": seed}).scalar_one()


@pytest.fixture(scope="module")
def client(bench_engine: Engine, tenant: uuid.UUID) -> Iterator[TestClient]:
    del tenant
    settings = Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "jwt_expire_minutes": 60,
        }
    )
    factory = sessionmaker(bind=bench_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=settings, engine=bench_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client


def _reads(engine: Engine) -> list[tuple[str, str, dict[str, Any], float]]:
    today = datetime.now(tz=UTC).date()
    quarter = {"from": str(today - timedelta(days=90)), "to": str(today)}
    year = {"from": str(today - timedelta(days=364)), "to": str(today)}
    site = str(_md5_uuid(engine, "site0"))
    return [
        ("overview, tenant, 3 months", "/api/v1/insights/overview", quarter, 1000),
        (
            "purchasing, tenant, 12 months by supplier",
            "/api/v1/insights/purchasing",
            {**year, "group_by": "supplier"},
            1000,
        ),
        ("stock, one site", "/api/v1/insights/stock", {"site_id": site}, 500),
        ("stock, tenant by barn", "/api/v1/insights/stock", {"group_by": "barn"}, 1200),
        ("waste, tenant, 12 months", "/api/v1/insights/waste", year, 800),
        ("expiry, tenant", "/api/v1/insights/expiry", {}, 500),
        ("tracking summary, tenant", "/api/v1/consumption-tracking/summary", {}, 750),
    ]


class _StatementProfile:
    """With ``INSIGHTS_BENCHMARK_PROFILE=1``, the slowest SQL statements of each read join the report."""

    def __init__(self, engine: Engine) -> None:
        self.enabled = os.environ.get("INSIGHTS_BENCHMARK_PROFILE") == "1"
        self._engine = engine
        self._timings: dict[str, list[float]] = {}

    def _before(self, _conn: Any, _cursor: Any, _statement: str, _params: Any, context: Any, _many: bool) -> None:
        context.bench_started = time.perf_counter()

    def _after(self, _conn: Any, _cursor: Any, statement: str, _params: Any, context: Any, _many: bool) -> None:
        compact = " ".join(statement.split())
        self._timings.setdefault(compact, []).append((time.perf_counter() - context.bench_started) * 1000)

    def __enter__(self) -> _StatementProfile:
        self._timings = {}
        if self.enabled:
            event.listen(self._engine, "before_cursor_execute", self._before)
            event.listen(self._engine, "after_cursor_execute", self._after)
        return self

    def __exit__(self, *_exc: object) -> None:
        if self.enabled:
            event.remove(self._engine, "before_cursor_execute", self._before)
            event.remove(self._engine, "after_cursor_execute", self._after)

    def slowest(self, requests: int, count: int = 6) -> list[str]:
        """SQL time per request, then the mean time and shape of the slowest statements."""
        total = sum(sum(v) for v in self._timings.values()) / requests
        statements = sum(len(v) for v in self._timings.values()) / requests
        means = sorted(((sum(v) / len(v), len(v) / requests, k) for k, v in self._timings.items()), reverse=True)
        shown = [(mean, calls, shape) for mean, calls, shape in means if mean >= 8][:count]

        def line(mean: float, calls: float, shape: str) -> str:
            shown_shape = f"{shape[:110]} … {shape[-70:]}" if len(shape) > 190 else shape
            return f"      {mean:8.1f} ms x{calls:4.1f}  {shown_shape}"

        return [
            f"      {total:8.1f} ms  SQL per request over {statements:.0f} statements",
            *(line(mean, calls, shape) for mean, calls, shape in shown),
        ]


def _python_hotspots(client: TestClient, path: str, params: dict[str, Any], headers: dict[str, str]) -> list[str]:
    """With ``INSIGHTS_BENCHMARK_PROFILE=1``, the functions that spend the most of one request."""
    profiler = cProfile.Profile()
    profiler.enable()
    client.get(path, params=params, headers=headers)
    profiler.disable()
    out = io.StringIO()
    pstats.Stats(profiler, stream=out).sort_stats("tottime").print_stats(8)
    lines = [line for line in out.getvalue().splitlines() if "{" in line or ".py:" in line]
    return [f"      {re.sub(r'/\S*/(?=[\w.]+\.py:)', '', line.strip())[:150]}" for line in lines[:8]]


def test_every_read_beats_its_p95_target(client: TestClient, bench_engine: Engine) -> None:
    headers = bearer_headers(access_token(client, tenant_slug=SLUG, email=EMAIL, password=PASSWORD))
    recorder = InMemoryQueryLatencyRecorder()
    profile = _StatementProfile(bench_engine)
    report: list[str] = []
    failures: list[str] = []
    for name, path, params, target in _reads(bench_engine):
        if ONLY and not any(part in name for part in ONLY):
            continue
        for _ in range(2):
            warm = client.get(path, params=params, headers=headers)
            assert warm.status_code == 200, (name, warm.json())
        size = 0
        with profile:
            for _ in range(ITERATIONS):
                started = time.perf_counter()
                response = client.get(path, params=params, headers=headers)
                recorder.record(query_name=name, duration_ms=(time.perf_counter() - started) * 1000)
                assert response.status_code == 200, (name, response.json())
                size = len(response.content)
        p95 = recorder.p95_ms(query_name=name) or 0.0
        samples = sorted(duration for sample_name, duration in recorder.samples if sample_name == name)
        median = samples[len(samples) // 2] if samples else 0.0
        report.append(
            f"{name:<45} p95 {p95:8.1f} ms  median {median:7.1f}  max {samples[-1] if samples else 0:7.1f}"
            f"  target {target:5d} ms  payload {size / 1024:7.1f} KB"
        )
        if profile.enabled:
            report.extend(profile.slowest(ITERATIONS, count=12))
            report.extend(_python_hotspots(client, path, params, headers))
        if p95 >= target:
            failures.append(f"{name}: p95 {p95:.1f} ms >= {target} ms")
        if size >= MAX_PAYLOAD_BYTES:
            failures.append(f"{name}: payload {size} bytes >= {MAX_PAYLOAD_BYTES}")
    print("\n" + "\n".join(report))  # noqa: T201  # the report is the point of an opt-in benchmark
    assert not failures, "\n".join([*report, "", *failures])


def _plan_nodes(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for child in node.get("Plans", ()):
        yield from _plan_nodes(child)


def test_the_lot_cost_join_uses_the_lot_index(bench_engine: Engine, tenant: uuid.UUID) -> None:
    captured: list[tuple[str, Any]] = []

    def capture(_conn: Any, _cursor: Any, statement: str, parameters: Any, _context: Any, _many: bool) -> None:
        if "lot_cost" in statement:
            captured.append((statement, parameters))

    session: Session = sessionmaker(bind=bench_engine)()
    try:
        set_tenant_rls_context(session, tenant)
        event.listen(bench_engine, "before_cursor_execute", capture)
        try:
            today = datetime.now(tz=UTC).date()
            SqlAlchemyInsightsQuery(session).consumed_cost(
                tenant_id=tenant, scope=FactFilter(), start=today - timedelta(days=90), end=today, group_by="none"
            )
        finally:
            event.remove(bench_engine, "before_cursor_execute", capture)
        statement, parameters = captured[0]
        raw = session.connection().exec_driver_sql(f"EXPLAIN (FORMAT JSON) {statement}", parameters).scalar_one()
    finally:
        session.close()
    plan = raw if isinstance(raw, list) else json.loads(raw)
    nodes = list(_plan_nodes(plan[0]["Plan"]))
    seq_scans = [n for n in nodes if n.get("Node Type") == "Seq Scan" and n.get("Relation Name") == "input_transaction"]
    assert not seq_scans, json.dumps(plan, indent=1)[:4000]
    assert any(n.get("Index Name") == "ix_input_txn_receipt_lot_cost" for n in nodes), json.dumps(plan, indent=1)[:4000]


def test_the_fixture_has_the_documented_shape(bench_engine: Engine, tenant: uuid.UUID) -> None:
    with bench_engine.connect() as conn:
        counts = {
            table: conn.execute(text(f"SELECT count(*) FROM {table} WHERE tenant_id = :t"), {"t": tenant}).scalar_one()  # noqa: S608
            for table in (
                "site",
                "barn",
                "bin",
                "inventory_item",
                "purchase_order_line",
                "inventory_lot",
                "input_transaction",
            )
        }
        oldest = conn.execute(text("SELECT min(occurred_at) FROM input_transaction")).scalar_one()
    assert counts == {
        "site": 5,
        "barn": 20,
        "bin": 1000,
        "inventory_item": 300,
        "purchase_order_line": 5000,
        "inventory_lot": 20_000,
        "input_transaction": 500_000,
    }
    assert oldest.date() <= date.today() - timedelta(days=700)
