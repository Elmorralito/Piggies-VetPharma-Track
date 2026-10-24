"""FR-9.1 / NFR-3.3 — Idempotency-Key replay and single state-change proofs."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import ReceiptValuation
from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    ConsumeInventoryCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.evaluate_reorder_policies import (
    EvaluateReorderPoliciesCommand,
    EvaluateReorderPoliciesHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.application.use_cases.receive_purchase_order_line import (
    ReceivePurchaseOrderLineCommand,
    ReceivePurchaseOrderLineHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_consumer import (
    SqlAlchemyInventoryConsumer,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_line_receiver import (
    SqlAlchemyPurchaseOrderLineReceiver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.reorder_policy_evaluator import (
    SqlAlchemyReorderPolicyEvaluator,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_settings_repository import (
    SqlAlchemyTenantSettingsRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from support.http_headers import bearer_headers
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for
from support.password_session import access_token


@pytest.fixture
def auth_settings() -> Settings:
    return Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "jwt_expire_minutes": 30,
        },
    )


@pytest.fixture
def api_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed_user(
    engine: Engine,
    *,
    slug: str,
    email: str,
    password: str,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """Create tenant + user + inventory_manager role; return (tenant_id, user_id, role_id)."""
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :n, :s, true)"),
            {"id": tenant_id, "n": slug, "s": slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:t, :id, :email, 'Lead', 'Lead', false, :hash)
                """
            ),
            {
                "t": tenant_id,
                "id": user_id,
                "email": email,
                "hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :name)"),
            {"t": tenant_id, "id": role_id, "code": ROLE_DISPATCH, "name": ROLE_DISPATCH},
        )
    return tenant_id, user_id, role_id


def _login(client: TestClient, *, slug: str, email: str, password: str) -> str:
    return access_token(client, tenant_slug=slug, email=email, password=password)


def _seed_stock(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
    role_id: uuid.UUID | None = None,
    quantity: Decimal = Decimal("20"),
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    site_id, barn_id, pen_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    source_bin, dest_bin = uuid.uuid4(), uuid.uuid4()
    item_id, lot_id = uuid.uuid4(), uuid.uuid4()
    received_at = datetime(2026, 1, 1, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S', 'S')"),
            {"t": tenant_id, "id": site_id},
        )
        if user_id is not None and role_id is not None:
            conn.execute(
                text(
                    """
                    INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                    VALUES (:t, :u, :r, :s)
                    """
                ),
                {"t": tenant_id, "u": user_id, "r": role_id, "s": site_id},
            )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :s, 'B', 'B')"),
            {"t": tenant_id, "id": barn_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :b, 'P', 'P')"),
            {"t": tenant_id, "id": pen_id, "b": barn_id},
        )
        for bin_id, code in ((source_bin, "SRC"), (dest_bin, "DST")):
            conn.execute(
                text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :p, :code, :code)"),
                {"t": tenant_id, "id": bin_id, "p": pen_id, "code": code},
            )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom, is_active
                ) VALUES (:t, :id, 'CODE1', 'Item', :cls, 'ea', true)
                """
            ),
            {"t": tenant_id, "id": item_id, "cls": ITEM_CLASS_SUPPLY},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, received_at
                ) VALUES (:t, :id, :item, :bin, 'L1', :at)
                """
            ),
            {
                "t": tenant_id,
                "id": lot_id,
                "item": item_id,
                "bin": source_bin,
                "at": received_at,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO input_transaction (
                    tenant_id, id, item_id, bin_id, lot_id, movement_type,
                    quantity, quantity_uom, occurred_at
                ) VALUES (
                    :t, :id, :item, :bin, :lot, 'transfer_in', :qty, 'ea', :at
                )
                """
            ),
            {
                "t": tenant_id,
                "id": uuid.uuid4(),
                "item": item_id,
                "bin": source_bin,
                "lot": lot_id,
                "qty": quantity,
                "at": received_at,
            },
        )
    return source_bin, dest_bin, item_id, lot_id


def test_missing_idempotency_key_returns_422(api_client: TestClient, db_engine: Engine) -> None:
    slug, email, password = "idem-missing", "a@ex.test", "s3cret-password"
    tenant_id, user_id, role_id = _seed_user(db_engine, slug=slug, email=email, password=password)
    source_bin, _dest, item_id, _lot = _seed_stock(db_engine, tenant_id=tenant_id, user_id=user_id, role_id=role_id)
    token = _login(api_client, slug=slug, email=email, password=password)
    response = api_client.post(
        "/api/v1/stock/consume",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "item_id": str(item_id),
            "bin_id": str(source_bin),
            "quantity": "1",
            "quantity_uom": "ea",
            "occurred_at": "2026-06-01T12:00:00Z",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["error_code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_consume_idempotent_replay_single_ledger_write(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    slug, email, password = "idem-consume", "a@ex.test", "s3cret-password"
    tenant_id, user_id, role_id = _seed_user(db_engine, slug=slug, email=email, password=password)
    source_bin, _dest, item_id, _lot = _seed_stock(db_engine, tenant_id=tenant_id, user_id=user_id, role_id=role_id)
    token = _login(api_client, slug=slug, email=email, password=password)
    key = str(uuid.uuid4())
    body = {
        "item_id": str(item_id),
        "bin_id": str(source_bin),
        "quantity": "3",
        "quantity_uom": "ea",
        "occurred_at": "2026-06-01T12:00:00Z",
    }
    first = api_client.post(
        "/api/v1/stock/consume",
        headers=bearer_headers(token, idempotency_key=key),
        json=body,
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    second = api_client.post(
        "/api/v1/stock/consume",
        headers=bearer_headers(token, idempotency_key=key),
        json=body,
    )
    assert second.status_code == 200
    assert second.json() == first_body

    with db_engine.connect() as conn:
        consumption_count = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :t AND movement_type = 'consumption'"),
            {"t": tenant_id},
        ).scalar_one()
        outbox_count = conn.execute(
            text("SELECT count(*) FROM outbox_event WHERE tenant_id = :t AND event_type = 'inventory.consumed'"),
            {"t": tenant_id},
        ).scalar_one()
    assert consumption_count == 1
    assert outbox_count == 1


def test_idempotency_key_payload_mismatch_returns_409(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    slug, email, password = "idem-conflict", "a@ex.test", "s3cret-password"
    tenant_id, user_id, role_id = _seed_user(db_engine, slug=slug, email=email, password=password)
    source_bin, _dest, item_id, _lot = _seed_stock(db_engine, tenant_id=tenant_id, user_id=user_id, role_id=role_id)
    token = _login(api_client, slug=slug, email=email, password=password)
    key = str(uuid.uuid4())
    base = {
        "item_id": str(item_id),
        "bin_id": str(source_bin),
        "quantity_uom": "ea",
        "occurred_at": "2026-06-01T12:00:00Z",
    }
    first = api_client.post(
        "/api/v1/stock/consume",
        headers=bearer_headers(token, idempotency_key=key),
        json={**base, "quantity": "1"},
    )
    assert first.status_code == 200, first.text
    conflict = api_client.post(
        "/api/v1/stock/consume",
        headers=bearer_headers(token, idempotency_key=key),
        json={**base, "quantity": "2"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["error_code"] == "IDEMPOTENCY_KEY_CONFLICT"


def test_transfer_complete_idempotent_replay_single_leg_pair(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    slug, email, password = "idem-xfer", "a@ex.test", "s3cret-password"
    tenant_id, user_id, role_id = _seed_user(db_engine, slug=slug, email=email, password=password)
    source_bin, dest_bin, item_id, lot_id = _seed_stock(
        db_engine,
        tenant_id=tenant_id,
        user_id=user_id,
        role_id=role_id,
        quantity=Decimal("8"),
    )
    token = _login(api_client, slug=slug, email=email, password=password)
    initiated = api_client.post(
        "/api/v1/transfers",
        headers=bearer_headers(token),
        json={
            "item_id": str(item_id),
            "lot_id": str(lot_id),
            "source_bin_id": str(source_bin),
            "destination_bin_id": str(dest_bin),
            "quantity": "8",
            "quantity_uom": "ea",
            "initiated_at": "2026-06-01T10:00:00Z",
        },
    )
    assert initiated.status_code == 201, initiated.text
    transfer_id = initiated.json()["transfer_id"]
    key = str(uuid.uuid4())
    body = {"completed_at": "2026-06-01T11:00:00Z"}
    first = api_client.post(
        f"/api/v1/transfers/{transfer_id}/complete",
        headers=bearer_headers(token, idempotency_key=key),
        json=body,
    )
    assert first.status_code == 200, first.text
    second = api_client.post(
        f"/api/v1/transfers/{transfer_id}/complete",
        headers=bearer_headers(token, idempotency_key=key),
        json=body,
    )
    assert second.status_code == 200
    assert second.json() == first.json()

    with db_engine.connect() as conn:
        legs = conn.execute(
            text(
                "SELECT count(*) FROM input_transaction "
                "WHERE tenant_id = :t AND movement_type IN ('transfer_out', 'transfer_in')"
            ),
            {"t": tenant_id},
        ).scalar_one()
        outbox = conn.execute(
            text("SELECT count(*) FROM outbox_event WHERE tenant_id = :t AND event_type = 'stock_transfer.completed'"),
            {"t": tenant_id},
        ).scalar_one()
    # Seed used one transfer_in; complete adds the paired out/in legs.
    assert legs == 3
    assert outbox == 1


def test_receive_handler_outbox_and_single_write_on_retry(db_engine: Engine) -> None:
    """NFR-3.3: receive has no HTTP route yet — prove idempotent handler retry via the gate."""
    tenant_id = uuid.uuid4()
    site_id, barn_id, pen_id, bin_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    supplier_id, item_id = uuid.uuid4(), uuid.uuid4()
    po_id, line_id = uuid.uuid4(), uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, 'R', :slug)"),
            {"id": tenant_id, "slug": f"recv-{tenant_id.hex[:8]}"},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S', 'S')"),
            {"t": tenant_id, "id": site_id},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :s, 'B', 'B')"),
            {"t": tenant_id, "id": barn_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :b, 'P', 'P')"),
            {"t": tenant_id, "id": pen_id, "b": barn_id},
        )
        conn.execute(
            text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :p, 'BIN', 'BIN')"),
            {"t": tenant_id, "id": bin_id, "p": pen_id},
        )
        conn.execute(
            text("INSERT INTO supplier (tenant_id, id, code, name) VALUES (:t, :id, 'SUP', 'Sup')"),
            {"t": tenant_id, "id": supplier_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom, is_active
                ) VALUES (:t, :id, 'CODE', 'Item', :cls, 'ea', true)
                """
            ),
            {"t": tenant_id, "id": item_id, "cls": ITEM_CLASS_SUPPLY},
        )
        conn.execute(
            text(
                """
                INSERT INTO purchase_order (
                    tenant_id, id, supplier_id, destination_site_id, po_number, confirmed_at
                ) VALUES (:t, :id, :sup, :site, 'PO-1', :at)
                """
            ),
            {
                "t": tenant_id,
                "id": po_id,
                "sup": supplier_id,
                "site": site_id,
                "at": datetime(2026, 1, 1, tzinfo=UTC),
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO purchase_order_line (
                    tenant_id, id, purchase_order_id, line_number, item_id,
                    qty_ordered, qty_uom, unit_cost, currency
                ) VALUES (
                    :t, :id, :po, 1, :item, 10, 'ea', 1.0, 'USD'
                )
                """
            ),
            {"t": tenant_id, "id": line_id, "po": po_id, "item": item_id},
        )

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    key = "recv-key-1"
    payload = {"line": str(line_id), "qty": "10", "lot_code": "LOT-R1"}
    calls = {"n": 0}

    def _run_once() -> None:
        session = factory()
        try:
            request = MagicMock()
            request.method = "POST"
            request.url.path = "/api/v1/receipts"
            gate = IdempotencyGate(
                session=session,
                tenant_id=tenant_id,
                request=request,
                idempotency_key=key,
            )
            handler = ReceivePurchaseOrderLineHandler(
                receiver=SqlAlchemyPurchaseOrderLineReceiver(session),
                locations=SqlAlchemyLocationSiteResolver(session),
                uow=SqlAlchemyUnitOfWork(session, commit_mode="flush"),
            )

            def execute() -> tuple[int, dict[str, str]]:
                calls["n"] += 1
                result = handler.handle(
                    tenant_id=tenant_id,
                    command=ReceivePurchaseOrderLineCommand(
                        purchase_order_line_id=line_id,
                        bin_id=bin_id,
                        lot_code="LOT-R1",
                        expiry_date=None,
                        received_at=datetime(2026, 6, 1, tzinfo=UTC),
                        valuation=ReceiptValuation(
                            quantity=Decimal("10"),
                            qty_uom="ea",
                            unit_cost=Decimal("1.000000"),
                            currency="USD",
                        ),
                    ),
                )
                return 200, {
                    "inventory_lot_id": str(result.inventory_lot_id),
                    "input_transaction_id": str(result.input_transaction_id),
                }

            gate.run(payload=payload, execute=execute)
        finally:
            session.close()

    _run_once()
    first_calls = calls["n"]
    assert first_calls == 1
    _run_once()
    assert calls["n"] == 1  # replay short-circuited; handler not invoked again

    with db_engine.connect() as conn:
        lots = conn.execute(
            text("SELECT count(*) FROM inventory_lot WHERE tenant_id = :t"),
            {"t": tenant_id},
        ).scalar_one()
        txns = conn.execute(
            text("SELECT count(*) FROM input_transaction WHERE tenant_id = :t AND movement_type = 'receipt'"),
            {"t": tenant_id},
        ).scalar_one()
        outbox = conn.execute(
            text("SELECT count(*) FROM outbox_event WHERE tenant_id = :t AND event_type = 'inventory.received'"),
            {"t": tenant_id},
        ).scalar_one()
    assert lots == 1
    assert txns == 1
    assert outbox == 1


def test_concurrent_same_key_consume_executes_once(db_engine: Engine) -> None:
    """Double-submit: two in-flight same-key requests must not both run the domain write."""
    slug, email, password = "idem-race", "race@ex.test", "s3cret-password"
    tenant_id, _user_id, _role_id = _seed_user(db_engine, slug=slug, email=email, password=password)
    source_bin, _dest, item_id, _lot = _seed_stock(db_engine, tenant_id=tenant_id, quantity=Decimal("2"))
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    key = "race-consume-1"
    payload = {
        "item_id": str(item_id),
        "bin_id": str(source_bin),
        "quantity": "2",
        "quantity_uom": "ea",
    }
    command = ConsumeInventoryCommand(
        item_id=item_id,
        bin_id=source_bin,
        quantity=Decimal("2"),
        quantity_uom="ea",
        occurred_at=datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
    )
    barrier = threading.Barrier(2)
    calls = {"n": 0}
    call_lock = threading.Lock()
    errors: list[BaseException] = []

    def _worker() -> None:
        session = factory()
        try:
            request = MagicMock()
            request.method = "POST"
            request.url.path = "/api/v1/stock/consume"
            gate = IdempotencyGate(
                session=session,
                tenant_id=tenant_id,
                request=request,
                idempotency_key=key,
            )
            handler = ConsumeInventoryHandler(
                consumer=SqlAlchemyInventoryConsumer(session),
                authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
                uom=UomCompatibilityService(
                    catalog=SqlAlchemyUomCatalogRepository(session),
                    items=SqlAlchemyCatalogQuery(session),
                ),
                settings=SqlAlchemyTenantSettingsRepository(session),
                uow=SqlAlchemyUnitOfWork(session, commit_mode="flush"),
            )

            def execute() -> tuple[int, dict[str, object]]:
                with call_lock:
                    calls["n"] += 1
                result = handler.handle(context=auth_context_for(tenant_id=tenant_id), command=command)
                return 200, {
                    "legs": [
                        {
                            "lot_id": str(leg.lot_id),
                            "input_transaction_id": str(leg.input_transaction_id),
                            "quantity": str(leg.quantity),
                        }
                        for leg in result.legs
                    ]
                }

            barrier.wait(timeout=10)
            gate.run(payload=payload, execute=execute)
        except BaseException as exc:  # noqa: BLE001 — collect for main thread
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=_worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    assert calls["n"] == 1
    with db_engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM input_transaction WHERE tenant_id = :t AND movement_type = 'consumption'"),
                {"t": tenant_id},
            ).scalar_one()
            == 1
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM idempotency_record WHERE tenant_id = :t AND idempotency_key = :k"),
                {"t": tenant_id, "k": key},
            ).scalar_one()
            == 1
        )


def test_consume_chaos_rollback_then_same_key_single_write(db_engine: Engine) -> None:
    """NFR-3.3: mid-flight crash (rollback before idempotency commit) then same-key retry."""
    slug, email, password = "idem-chaos", "a@ex.test", "s3cret-password"
    tenant_id, _user_id, _role_id = _seed_user(db_engine, slug=slug, email=email, password=password)
    source_bin, _dest, item_id, _lot = _seed_stock(db_engine, tenant_id=tenant_id)
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    key = "chaos-consume-1"
    payload = {
        "item_id": str(item_id),
        "bin_id": str(source_bin),
        "quantity": "2",
        "quantity_uom": "ea",
    }
    command = ConsumeInventoryCommand(
        item_id=item_id,
        bin_id=source_bin,
        quantity=Decimal("2"),
        quantity_uom="ea",
        occurred_at=datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
    )

    # Crash after domain flush, before idempotency record is committed.
    session = factory()
    try:
        handler = ConsumeInventoryHandler(
            consumer=SqlAlchemyInventoryConsumer(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uom=UomCompatibilityService(
                catalog=SqlAlchemyUomCatalogRepository(session),
                items=SqlAlchemyCatalogQuery(session),
            ),
            settings=SqlAlchemyTenantSettingsRepository(session),
            uow=SqlAlchemyUnitOfWork(session, commit_mode="flush"),
        )
        handler.handle(context=auth_context_for(tenant_id=tenant_id), command=command)
        session.rollback()
    finally:
        session.close()

    with db_engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM input_transaction WHERE tenant_id = :t AND movement_type = 'consumption'"),
                {"t": tenant_id},
            ).scalar_one()
            == 0
        )

    calls = {"n": 0}

    def _gated_consume() -> None:
        session = factory()
        try:
            request = MagicMock()
            request.method = "POST"
            request.url.path = "/api/v1/stock/consume"
            gate = IdempotencyGate(
                session=session,
                tenant_id=tenant_id,
                request=request,
                idempotency_key=key,
            )
            handler = ConsumeInventoryHandler(
                consumer=SqlAlchemyInventoryConsumer(session),
                authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
                uom=UomCompatibilityService(
                    catalog=SqlAlchemyUomCatalogRepository(session),
                    items=SqlAlchemyCatalogQuery(session),
                ),
                settings=SqlAlchemyTenantSettingsRepository(session),
                uow=SqlAlchemyUnitOfWork(session, commit_mode="flush"),
            )

            def execute() -> tuple[int, dict[str, object]]:
                calls["n"] += 1
                result = handler.handle(context=auth_context_for(tenant_id=tenant_id), command=command)
                return 200, {
                    "legs": [
                        {
                            "lot_id": str(leg.lot_id),
                            "input_transaction_id": str(leg.input_transaction_id),
                            "quantity": str(leg.quantity),
                        }
                        for leg in result.legs
                    ]
                }

            gate.run(payload=payload, execute=execute)
        finally:
            session.close()

    _gated_consume()
    assert calls["n"] == 1
    _gated_consume()
    assert calls["n"] == 1

    with db_engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM input_transaction WHERE tenant_id = :t AND movement_type = 'consumption'"),
                {"t": tenant_id},
            ).scalar_one()
            == 1
        )
        assert (
            conn.execute(
                text("SELECT count(*) FROM outbox_event WHERE tenant_id = :t AND event_type = 'inventory.consumed'"),
                {"t": tenant_id},
            ).scalar_one()
            == 1
        )


def test_http_evaluate_persists_failed_job_run_under_flush_uow(db_engine: Engine) -> None:
    """Flush-only UoW + gate re-raise must still durable-commit failed scheduled_job_run."""
    tenant_id, _user_id, _role_id = _seed_user(
        db_engine, slug="eval-fail", email="eval-fail@ex.test", password="s3cret-password"
    )
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    started_at = datetime(2026, 9, 15, 12, 0, tzinfo=UTC)

    class BoomEvaluator(SqlAlchemyReorderPolicyEvaluator):
        def evaluate(self, *, tenant_id: uuid.UUID, request):  # type: ignore[no-untyped-def]
            raise RuntimeError("evaluate exploded")

    session = factory()
    try:
        request = MagicMock()
        request.method = "POST"
        request.url.path = "/api/v1/replenishment/evaluate"
        gate = IdempotencyGate(
            session=session,
            tenant_id=tenant_id,
            request=request,
            idempotency_key="eval-fail-key-1",
        )
        handler = EvaluateReorderPoliciesHandler(
            evaluator=BoomEvaluator(session),
            uow=SqlAlchemyUnitOfWork(session, commit_mode="flush"),
        )

        def execute() -> tuple[int, dict[str, str]]:
            handler.handle(
                tenant_id=tenant_id,
                command=EvaluateReorderPoliciesCommand(started_at=started_at),
            )
            return 200, {"ok": "true"}

        with pytest.raises(RuntimeError, match="evaluate exploded"):
            gate.run(payload={}, execute=execute)
    finally:
        # Mirrors get_db_session: close without a gate success commit.
        session.close()

    with db_engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT status, error_message FROM scheduled_job_run
                WHERE tenant_id = :t AND status = 'failed'
                """
            ),
            {"t": tenant_id},
        ).one()
    assert row.status == "failed"
    assert row.error_message == "RuntimeError: evaluation failed"
