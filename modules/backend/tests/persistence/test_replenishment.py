"""Persistence tests for stock policies and replenishment requests (FR-7.1–7.4 / NFR-1.3)."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.use_cases.approve_replenishment_request import (
    ApproveReplenishmentRequestCommand,
    ApproveReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.dispatch_replenishment_request import (
    DispatchReplenishmentRequestCommand,
    DispatchReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.evaluate_reorder_policies import (
    EvaluateReorderPoliciesCommand,
    EvaluateReorderPoliciesHandler,
)
from piggies_vetpharma_track.application.use_cases.upsert_stock_policy import (
    UpsertStockPolicyCommand,
    UpsertStockPolicyHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.roles import ROLE_APPROVER, ROLE_DISPATCH
from piggies_vetpharma_track.domain.replenishment import (
    STATUS_APPROVED,
    STATUS_DISPATCHED,
    STATUS_DRAFT,
    DispatchNotApprovedError,
    StaleVersionError,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.reorder_policy_evaluator import (
    JOB_NAME_REORDER_POLICY_EVAL,
    SqlAlchemyReorderPolicyEvaluator,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.replenishment_request import (
    SqlAlchemyReplenishmentRequestWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_policy import (
    SqlAlchemyStockPolicyWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def _insert_tenant(engine: Engine) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, 'T', :slug, true)"),
            {"id": tenant_id, "slug": f"t-{tenant_id.hex[:8]}"},
        )
    return tenant_id


def _insert_user(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
    user_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'User', 'User', false, 'x')
                """
            ),
            {"tenant_id": tenant_id, "id": user_id, "email": f"{user_id.hex}@ex.test"},
        )
    return user_id


def _insert_bin_hierarchy(engine: Engine, *, tenant_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S1', 'Site')"),
            {"t": tenant_id, "id": site_id},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :site_id, 'B1', 'Barn')"),
            {"t": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :barn_id, 'P1', 'Pen')"),
            {"t": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :pen_id, 'BIN1', 'Bin')"),
            {"t": tenant_id, "id": bin_id, "pen_id": pen_id},
        )
    return site_id, bin_id


def _insert_item(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
    item_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item
                    (tenant_id, id, code, name, item_class, base_uom, is_active)
                VALUES (:t, :id, 'ITEM', 'Item', :cls, 'ea', true)
                """
            ),
            {"t": tenant_id, "id": item_id, "cls": ITEM_CLASS_SUPPLY},
        )
    return item_id


def _insert_on_hand(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    quantity: Decimal,
) -> None:
    lot_id = uuid.uuid4()
    received_at = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code,
                    expiry_date, received_at
                )
                VALUES (
                    :t, :id, :item_id, :bin_id, 'L1',
                    :expiry_date, :received_at
                )
                """
            ),
            {
                "t": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "expiry_date": date(2027, 1, 1),
                "received_at": received_at,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO input_transaction (
                    tenant_id, id, item_id, bin_id, lot_id, movement_type,
                    quantity, quantity_uom, occurred_at
                )
                VALUES (
                    :t, :id, :item_id, :bin_id, :lot_id, 'transfer_in',
                    :qty, 'ea', :occurred_at
                )
                """
            ),
            {
                "t": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_id": lot_id,
                "qty": quantity,
                "occurred_at": received_at,
            },
        )


def _grant_role(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    site_id: uuid.UUID,
    role_code: str,
) -> None:
    role_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :code)"),
            {"t": tenant_id, "id": role_id, "code": role_code},
        )
        conn.execute(
            text(
                """
                INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                VALUES (:t, :user_id, :role_id, :site_id)
                """
            ),
            {"t": tenant_id, "user_id": user_id, "role_id": role_id, "site_id": site_id},
        )


def _auth(tenant_id: uuid.UUID, user_id: uuid.UUID) -> AuthContext:
    return AuthContext(
        tenant_id=tenant_id,
        user_id=user_id,
        email="u@ex.test",
        role_codes=(),
        site_role_grants=(),
    )


def test_stock_policy_stores_inputs_and_derives_reorder_point(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    _site_id, bin_id = _insert_bin_hierarchy(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    try:
        handler = UpsertStockPolicyHandler(
            writer=SqlAlchemyStockPolicyWriter(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uow=SqlAlchemyUnitOfWork(session),
        )
        snap = handler.handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=UpsertStockPolicyCommand(
                item_id=item_id,
                bin_id=bin_id,
                average_daily_demand=Decimal("10"),
                lead_time_days=Decimal("3"),
                safety_stock=Decimal("5"),
                quantity_uom="ea",
            ),
        )
    finally:
        session.close()

    assert snap.reorder_point == Decimal("35")
    with db_engine.connect() as conn:
        cols = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_name = 'stock_policy'
                    """
                )
            )
        }
        assert "reorder_point" not in cols
        assert "average_daily_demand" in cols


def test_evaluate_creates_deduplicated_drafts_and_never_approves(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    _site_id, bin_id = _insert_bin_hierarchy(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    _insert_on_hand(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("10"),
    )

    session_factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        UpsertStockPolicyHandler(
            writer=SqlAlchemyStockPolicyWriter(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=UpsertStockPolicyCommand(
                item_id=item_id,
                bin_id=bin_id,
                average_daily_demand=Decimal("10"),
                lead_time_days=Decimal("3"),
                safety_stock=Decimal("5"),
                quantity_uom="ea",
            ),
        )
        first = EvaluateReorderPoliciesHandler(
            evaluator=SqlAlchemyReorderPolicyEvaluator(session),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            tenant_id=tenant_id,
            command=EvaluateReorderPoliciesCommand(
                started_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
            ),
        )
        second = EvaluateReorderPoliciesHandler(
            evaluator=SqlAlchemyReorderPolicyEvaluator(session),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            tenant_id=tenant_id,
            command=EvaluateReorderPoliciesCommand(
                started_at=datetime(2026, 9, 11, 13, 0, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    assert len(first.drafts_created) == 1
    assert first.drafts_created[0].item_id == item_id
    assert second.drafts_skipped_duplicate == 1
    assert second.drafts_created == ()

    with db_engine.connect() as conn:
        statuses = list(
            conn.execute(
                text("SELECT status FROM replenishment_request WHERE tenant_id = :t"),
                {"t": tenant_id},
            ).scalars()
        )
        assert statuses == [STATUS_DRAFT]
        jobs = list(
            conn.execute(
                text("SELECT job_name, status FROM scheduled_job_run WHERE tenant_id = :t ORDER BY started_at"),
                {"t": tenant_id},
            )
        )
        assert all(row[0] == JOB_NAME_REORDER_POLICY_EVAL for row in jobs)
        assert all(row[1] == "succeeded" for row in jobs)


def test_dispatch_without_approval_creates_no_purchase_action(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    site_id, bin_id = _insert_bin_hierarchy(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    user_id = _insert_user(db_engine, tenant_id=tenant_id)
    _grant_role(
        db_engine,
        tenant_id=tenant_id,
        user_id=user_id,
        site_id=site_id,
        role_code=ROLE_DISPATCH,
    )
    _insert_on_hand(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("1"),
    )

    session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    try:
        UpsertStockPolicyHandler(
            writer=SqlAlchemyStockPolicyWriter(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=UpsertStockPolicyCommand(
                item_id=item_id,
                bin_id=bin_id,
                average_daily_demand=Decimal("10"),
                lead_time_days=Decimal("1"),
                safety_stock=Decimal("0"),
                quantity_uom="ea",
            ),
        )
        eval_result = EvaluateReorderPoliciesHandler(
            evaluator=SqlAlchemyReorderPolicyEvaluator(session),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            tenant_id=tenant_id,
            command=EvaluateReorderPoliciesCommand(
                started_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
            ),
        )
        request_id = eval_result.drafts_created[0].request_id
        grants = SqlAlchemySiteRoleGrantRepository(session)
        authorizer = AuthorizeSiteScopedActionHandler(
            grants=grants,
            locations=SqlAlchemyLocationSiteResolver(session),
        )
        with pytest.raises(DispatchNotApprovedError):
            DispatchReplenishmentRequestHandler(
                writer=SqlAlchemyReplenishmentRequestWriter(session),
                authorizer=authorizer,
                uow=SqlAlchemyUnitOfWork(session),
            ).handle(
                context=_auth(tenant_id, user_id),
                command=DispatchReplenishmentRequestCommand(
                    request_id=request_id,
                    dispatched_at=datetime(2026, 9, 11, 14, 0, tzinfo=UTC),
                ),
            )
    finally:
        session.close()

    with db_engine.connect() as conn:
        status = conn.execute(
            text("SELECT status FROM replenishment_request WHERE id = :id"),
            {"id": request_id},
        ).scalar_one()
        assert status == STATUS_DRAFT
        po_count = conn.execute(text("SELECT count(*) FROM purchase_order")).scalar_one()
        assert po_count == 0


def test_concurrent_approve_one_wins_other_stale(db_engine: Engine) -> None:
    """NFR-1.3: only one versioned approval persists; loser gets STALE_VERSION."""
    tenant_id = _insert_tenant(db_engine)
    site_id, bin_id = _insert_bin_hierarchy(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    user_a = _insert_user(db_engine, tenant_id=tenant_id)
    user_b = _insert_user(db_engine, tenant_id=tenant_id)
    _grant_role(
        db_engine,
        tenant_id=tenant_id,
        user_id=user_a,
        site_id=site_id,
        role_code=ROLE_APPROVER,
    )
    # Second approver needs its own role row (unique code per tenant) — reuse same role.
    with db_engine.begin() as conn:
        role_id = conn.execute(
            text("SELECT id FROM role WHERE tenant_id = :t AND code = :code"),
            {"t": tenant_id, "code": ROLE_APPROVER},
        ).scalar_one()
        conn.execute(
            text(
                """
                INSERT INTO user_role (tenant_id, user_id, role_id, site_id)
                VALUES (:t, :user_id, :role_id, :site_id)
                """
            ),
            {"t": tenant_id, "user_id": user_b, "role_id": role_id, "site_id": site_id},
        )
    _insert_on_hand(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("1"),
    )

    session_factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    bootstrap = session_factory()
    try:
        UpsertStockPolicyHandler(
            writer=SqlAlchemyStockPolicyWriter(bootstrap),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(bootstrap)),
            uow=SqlAlchemyUnitOfWork(bootstrap),
        ).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=UpsertStockPolicyCommand(
                item_id=item_id,
                bin_id=bin_id,
                average_daily_demand=Decimal("10"),
                lead_time_days=Decimal("1"),
                safety_stock=Decimal("0"),
                quantity_uom="ea",
            ),
        )
        request_id = (
            EvaluateReorderPoliciesHandler(
                evaluator=SqlAlchemyReorderPolicyEvaluator(bootstrap),
                uow=SqlAlchemyUnitOfWork(bootstrap),
            )
            .handle(
                tenant_id=tenant_id,
                command=EvaluateReorderPoliciesCommand(
                    started_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
                ),
            )
            .drafts_created[0]
            .request_id
        )
    finally:
        bootstrap.close()

    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker(user_id: uuid.UUID) -> None:
        session = session_factory()
        try:
            grants = SqlAlchemySiteRoleGrantRepository(session)
            authorizer = AuthorizeSiteScopedActionHandler(
                grants=grants,
                locations=SqlAlchemyLocationSiteResolver(session),
            )
            handler = ApproveReplenishmentRequestHandler(
                writer=SqlAlchemyReplenishmentRequestWriter(session),
                authorizer=authorizer,
                uow=SqlAlchemyUnitOfWork(session),
            )
            barrier.wait(timeout=10)
            result = handler.handle(
                context=_auth(tenant_id, user_id),
                command=ApproveReplenishmentRequestCommand(
                    request_id=request_id,
                    expected_version=1,
                    decided_at=datetime(2026, 9, 11, 15, 0, tzinfo=UTC),
                ),
            )
            with lock:
                outcomes.append(result.status)
        except Exception as exc:  # noqa: BLE001 — collect race outcomes
            with lock:
                outcomes.append(type(exc).__name__)
        finally:
            session.close()

    threads = [
        threading.Thread(target=worker, args=(user_a,)),
        threading.Thread(target=worker, args=(user_b,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert outcomes.count(STATUS_APPROVED) == 1
    assert outcomes.count(StaleVersionError.__name__) == 1

    with db_engine.connect() as conn:
        row = conn.execute(
            text("SELECT status, version, decided_by_user_id FROM replenishment_request WHERE id = :id"),
            {"id": request_id},
        ).one()
        assert row[0] == STATUS_APPROVED
        assert row[1] == 2
        assert row[2] in {user_a, user_b}


def test_approved_dispatch_transitions_without_creating_po(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    site_id, bin_id = _insert_bin_hierarchy(db_engine, tenant_id=tenant_id)
    item_id = _insert_item(db_engine, tenant_id=tenant_id)
    approver_id = _insert_user(db_engine, tenant_id=tenant_id)
    dispatcher_id = _insert_user(db_engine, tenant_id=tenant_id)
    _grant_role(
        db_engine,
        tenant_id=tenant_id,
        user_id=approver_id,
        site_id=site_id,
        role_code=ROLE_APPROVER,
    )
    _grant_role(
        db_engine,
        tenant_id=tenant_id,
        user_id=dispatcher_id,
        site_id=site_id,
        role_code=ROLE_DISPATCH,
    )
    _insert_on_hand(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("1"),
    )

    session = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)()
    try:
        UpsertStockPolicyHandler(
            writer=SqlAlchemyStockPolicyWriter(session),
            authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=UpsertStockPolicyCommand(
                item_id=item_id,
                bin_id=bin_id,
                average_daily_demand=Decimal("10"),
                lead_time_days=Decimal("1"),
                safety_stock=Decimal("0"),
                quantity_uom="ea",
            ),
        )
        request_id = (
            EvaluateReorderPoliciesHandler(
                evaluator=SqlAlchemyReorderPolicyEvaluator(session),
                uow=SqlAlchemyUnitOfWork(session),
            )
            .handle(
                tenant_id=tenant_id,
                command=EvaluateReorderPoliciesCommand(
                    started_at=datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
                ),
            )
            .drafts_created[0]
            .request_id
        )
        grants = SqlAlchemySiteRoleGrantRepository(session)
        authorizer = AuthorizeSiteScopedActionHandler(
            grants=grants,
            locations=SqlAlchemyLocationSiteResolver(session),
        )
        ApproveReplenishmentRequestHandler(
            writer=SqlAlchemyReplenishmentRequestWriter(session),
            authorizer=authorizer,
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            context=_auth(tenant_id, approver_id),
            command=ApproveReplenishmentRequestCommand(
                request_id=request_id,
                expected_version=1,
                decided_at=datetime(2026, 9, 11, 15, 0, tzinfo=UTC),
            ),
        )
        dispatched = DispatchReplenishmentRequestHandler(
            writer=SqlAlchemyReplenishmentRequestWriter(session),
            authorizer=authorizer,
            uow=SqlAlchemyUnitOfWork(session),
        ).handle(
            context=_auth(tenant_id, dispatcher_id),
            command=DispatchReplenishmentRequestCommand(
                request_id=request_id,
                dispatched_at=datetime(2026, 9, 11, 16, 0, tzinfo=UTC),
            ),
        )
    finally:
        session.close()

    assert dispatched.status == STATUS_DISPATCHED
    with db_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM purchase_order")).scalar_one() == 0
