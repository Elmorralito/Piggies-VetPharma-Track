"""FR-8.1–FR-8.4 — VFD gate, dose lock, withdrawal, expiry/dose alerts."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.consume_inventory import (
    ConsumeInventoryCommand,
    ConsumeInventoryHandler,
)
from piggies_vetpharma_track.application.use_cases.correct_ledger_entry import (
    CorrectLedgerEntryCommand,
    CorrectLedgerEntryHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import UomCompatibilityService
from piggies_vetpharma_track.application.use_cases.query_withdrawal_clearance import (
    QueryWithdrawalClearanceCommand,
    QueryWithdrawalClearanceHandler,
)
from piggies_vetpharma_track.application.use_cases.reconstruct_vfd_evidence import (
    ReconstructVfdEvidenceCommand,
    ReconstructVfdEvidenceHandler,
)
from piggies_vetpharma_track.application.use_cases.scan_vfds_expiring_soon import (
    ScanVfdsExpiringSoonCommand,
    ScanVfdsExpiringSoonHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_MEDICAL_PRODUCT, ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.compliance import (
    DoseLimitExceededError,
    DoseUomMismatchError,
    VfdAuthorizationRequiredError,
    VfdNotApplicableError,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_consumer import (
    SqlAlchemyInventoryConsumer,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_corrector import (
    SqlAlchemyLedgerCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_settings_repository import (
    SqlAlchemyTenantSettingsRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.vfd_evidence import (
    SqlAlchemyVfdEvidenceQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.vfd_expiry_scanner import (
    SqlAlchemyVfdExpiryScanner,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.withdrawal_clearance import (
    SqlAlchemyWithdrawalClearanceQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from support.ledger_auth import PresenceLedgerAuthorizer, auth_context_for


def _insert_tenant(engine: Engine) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": "T", "slug": f"t-{tenant_id.hex[:8]}"},
        )
    return tenant_id


def _insert_actor(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
    user_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'Actor', 'Actor', false, 'hash')
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": f"a-{user_id.hex[:8]}@example.com",
            },
        )
    return user_id


def _insert_site_bin(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    timezone: str = "UTC",
) -> tuple[uuid.UUID, uuid.UUID]:
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    pen_id = uuid.uuid4()
    bin_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO site (tenant_id, id, code, name, timezone)"
                " VALUES (:tenant_id, :id, 'S1', 'Site', :timezone)"
            ),
            {"tenant_id": tenant_id, "id": site_id, "timezone": timezone},
        )
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :id, :site_id, 'B1', 'Barn')"
            ),
            {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text(
                "INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :id, :barn_id, 'P1', 'Pen')"
            ),
            {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'BIN1', 'Bin')"
            ),
            {"tenant_id": tenant_id, "id": bin_id, "pen_id": pen_id},
        )
    return site_id, bin_id


def _insert_medical_item(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    requires_vfd: bool = True,
    withdrawal_days: int = 7,
    code: str = "MED-1",
) -> uuid.UUID:
    item_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (
                    :tenant_id, :id, :code, :name, :item_class, 'mg'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "code": code,
                "name": code,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO medical_product (
                    tenant_id, id, item_class, requires_vfd,
                    withdrawal_days, storage_condition
                )
                VALUES (
                    :tenant_id, :id, :item_class, :requires_vfd,
                    :withdrawal_days, 'ambient'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_MEDICAL_PRODUCT,
                "requires_vfd": requires_vfd,
                "withdrawal_days": withdrawal_days,
            },
        )
    return item_id


def _insert_group(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
) -> uuid.UUID:
    group_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO animal_group (tenant_id, id, site_id, code, name)
                VALUES (:tenant_id, :id, :site_id, 'G1', 'Group 1')
                """
            ),
            {"tenant_id": tenant_id, "id": group_id, "site_id": site_id},
        )
    return group_id


def _insert_vfd(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    animal_group_id: uuid.UUID,
    dose_limit: Decimal = Decimal("100"),
    valid_from: datetime | None = None,
    valid_to: datetime | None = None,
    revoked_at: datetime | None = None,
    version: int = 1,
    authorization_code: str = "VFD-A",
) -> uuid.UUID:
    vfd_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO vfd (
                    tenant_id, id, authorization_code, version, item_id,
                    animal_group_id, dose_limit, dose_uom, valid_from, valid_to,
                    revoked_at
                )
                VALUES (
                    :tenant_id, :id, :authorization_code, :version, :item_id,
                    :animal_group_id, :dose_limit, 'mg', :valid_from, :valid_to,
                    :revoked_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": vfd_id,
                "authorization_code": authorization_code,
                "version": version,
                "item_id": item_id,
                "animal_group_id": animal_group_id,
                "dose_limit": dose_limit,
                "valid_from": valid_from or datetime(2026, 1, 1, tzinfo=UTC),
                "valid_to": valid_to or datetime(2026, 12, 31, tzinfo=UTC),
                "revoked_at": revoked_at,
            },
        )
    return vfd_id


def _seed_lot(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    quantity: Decimal = Decimal("500"),
) -> uuid.UUID:
    lot_id = uuid.uuid4()
    received_at = datetime(2026, 1, 1, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, expiry_date, received_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_code, :expiry, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_code": f"L-{lot_id.hex[:6]}",
                "expiry": datetime(2027, 1, 1, tzinfo=UTC).date(),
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
                    :tenant_id, :id, :item_id, :bin_id, :lot_id, 'transfer_in',
                    :quantity, 'mg', :occurred_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": uuid.uuid4(),
                "item_id": item_id,
                "bin_id": bin_id,
                "lot_id": lot_id,
                "quantity": quantity,
                "occurred_at": received_at,
            },
        )
    return lot_id


def _handler(session: Session) -> ConsumeInventoryHandler:
    return ConsumeInventoryHandler(
        consumer=SqlAlchemyInventoryConsumer(session),
        authorizer=PresenceLedgerAuthorizer(SqlAlchemyLocationSiteResolver(session)),
        uom=UomCompatibilityService(
            catalog=SqlAlchemyUomCatalogRepository(session),
            items=SqlAlchemyCatalogQuery(session),
        ),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
    )


def test_requires_vfd_blocks_without_vfd_id(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    _site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        with pytest.raises(VfdAuthorizationRequiredError):
            _handler(session).handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=ConsumeInventoryCommand(
                    item_id=item_id,
                    bin_id=bin_id,
                    quantity=Decimal("10"),
                    quantity_uom="mg",
                    occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                ),
            )
        count = session.execute(
            text("SELECT count(*) FROM input_transaction WHERE movement_type = 'consumption'")
        ).scalar_one()
        assert count == 0
    finally:
        session.close()


def test_expired_vfd_returns_before_ledger_write(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        valid_to=datetime(2026, 1, 31, tzinfo=UTC),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        with pytest.raises(VfdNotApplicableError):
            _handler(session).handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=ConsumeInventoryCommand(
                    item_id=item_id,
                    bin_id=bin_id,
                    quantity=Decimal("10"),
                    quantity_uom="mg",
                    actor_user_id=actor_id,
                    occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                    vfd_id=vfd_id,
                ),
            )
        count = session.execute(
            text("SELECT count(*) FROM input_transaction WHERE movement_type = 'consumption'")
        ).scalar_one()
        assert count == 0
    finally:
        session.close()


def test_successful_consume_stores_vfd_evidence(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        dose_limit=Decimal("100"),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        result = _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("25"),
                quantity_uom="mg",
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                vfd_id=vfd_id,
                correlation_id=uuid.uuid4(),
            ),
        )
        assert result.vfd_id == vfd_id
        row = session.execute(
            text(
                """
                SELECT vfd_id, vfd_version, animal_group_id, quantity
                FROM input_transaction WHERE id = :id
                """
            ),
            {"id": result.legs[0].input_transaction_id},
        ).one()
        assert row.vfd_id == vfd_id
        assert row.vfd_version == 1
        assert row.animal_group_id == group_id
        assert row.quantity == Decimal("-25")
    finally:
        session.close()


def test_dose_limit_exact_is_legal_and_overshoot_422(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        dose_limit=Decimal("50"),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("50"),
                quantity_uom="mg",
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                vfd_id=vfd_id,
            ),
        )
        with pytest.raises(DoseLimitExceededError) as exc:
            _handler(session).handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=ConsumeInventoryCommand(
                    item_id=item_id,
                    bin_id=bin_id,
                    quantity=Decimal("1"),
                    quantity_uom="mg",
                    actor_user_id=actor_id,
                    occurred_at=datetime(2026, 6, 2, tzinfo=UTC),
                    vfd_id=vfd_id,
                ),
            )
        assert exc.value.error_code == "DOSE_LIMIT_EXCEEDED"
        assert Decimal(exc.value.details["already_consumed"]) == Decimal("50")
    finally:
        session.close()


def test_correction_reduces_net_dose_without_phantom(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        dose_limit=Decimal("40"),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        consumed = _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("40"),
                quantity_uom="mg",
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                vfd_id=vfd_id,
            ),
        )
        corrector = CorrectLedgerEntryHandler(
            corrector=SqlAlchemyLedgerCorrector(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        corrector.handle(
            tenant_id=tenant_id,
            command=CorrectLedgerEntryCommand(
                original_transaction_id=consumed.legs[0].input_transaction_id,
                occurred_at=datetime(2026, 6, 1, 1, tzinfo=UTC),
            ),
        )
        # After full offset, another 40 should succeed (no phantom dose).
        again = _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("40"),
                quantity_uom="mg",
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 6, 2, tzinfo=UTC),
                vfd_id=vfd_id,
            ),
        )
        assert again.vfd_id == vfd_id
        adj = session.execute(
            text(
                """
                SELECT vfd_id FROM input_transaction
                WHERE movement_type = 'adjustment' AND corrects_transaction_id = :id
                """
            ),
            {"id": consumed.legs[0].input_transaction_id},
        ).scalar_one()
        assert adj == vfd_id
    finally:
        session.close()


def test_concurrent_dose_consumers_cannot_overshoot(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        dose_limit=Decimal("100"),
    )
    _seed_lot(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=bin_id,
        quantity=Decimal("1000"),
    )

    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        factory = sessionmaker(bind=db_engine)
        session = factory()
        try:
            barrier.wait(timeout=10)
            try:
                _handler(session).handle(
                    context=auth_context_for(tenant_id=tenant_id),
                    command=ConsumeInventoryCommand(
                        item_id=item_id,
                        bin_id=bin_id,
                        quantity=Decimal("60"),
                        quantity_uom="mg",
                        actor_user_id=actor_id,
                        occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                        vfd_id=vfd_id,
                    ),
                )
                with lock:
                    outcomes.append("ok")
            except DoseLimitExceededError:
                with lock:
                    outcomes.append("rejected")
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(outcomes) == ["ok", "rejected"]
    with db_engine.connect() as conn:
        total = conn.execute(
            text(
                """
                SELECT coalesce(sum(quantity), 0) FROM input_transaction
                WHERE tenant_id = :tenant_id AND vfd_id = :vfd_id
                """
            ),
            {"tenant_id": tenant_id, "vfd_id": vfd_id},
        ).scalar_one()
    assert -Decimal(str(total)) == Decimal("60")


def test_withdrawal_clearance_from_consumption_not_vfd_issuance(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(
        db_engine,
        tenant_id=tenant_id,
        timezone="America/Chicago",
    )
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id, withdrawal_days=7)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        valid_from=datetime(2026, 1, 1, tzinfo=UTC),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("10"),
                quantity_uom="mg",
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 6, 1, 18, 0, tzinfo=UTC),
                vfd_id=vfd_id,
            ),
        )
        result = QueryWithdrawalClearanceHandler(
            query=SqlAlchemyWithdrawalClearanceQuery(session),
        ).handle(
            tenant_id=tenant_id,
            command=QueryWithdrawalClearanceCommand(
                animal_group_id=group_id,
                item_id=item_id,
                as_of=datetime(2026, 6, 5, tzinfo=UTC),
            ),
        )
        assert result.last_treatment_date is not None
        assert result.clear_date is not None
        assert result.is_clear_now is False
        assert result.timezone == "America/Chicago"
    finally:
        session.close()


def test_vfd_expiry_scan_dedupes_and_dose_warning_emits(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    as_of = datetime(2026, 9, 1, tzinfo=UTC)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        dose_limit=Decimal("100"),
        valid_to=as_of + timedelta(days=5),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        scan = ScanVfdsExpiringSoonHandler(
            scanner=SqlAlchemyVfdExpiryScanner(session),
            uow=SqlAlchemyUnitOfWork(session),
        )
        first = scan.handle(
            tenant_id=tenant_id,
            command=ScanVfdsExpiringSoonCommand(
                as_of=as_of,
                within_days=14,
                started_at=as_of,
                correlation_id=uuid.uuid4(),
            ),
        )
        assert len(first.alerts_emitted) == 1
        assert first.alerts_emitted[0].vfd_id == vfd_id
        second = scan.handle(
            tenant_id=tenant_id,
            command=ScanVfdsExpiringSoonCommand(
                as_of=as_of,
                within_days=14,
                started_at=as_of + timedelta(minutes=1),
            ),
        )
        assert len(second.alerts_emitted) == 0
        assert second.alerts_skipped_duplicate == 1

        result = _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("80"),
                quantity_uom="mg",
                actor_user_id=actor_id,
                occurred_at=as_of,
                vfd_id=vfd_id,
                correlation_id=uuid.uuid4(),
                dose_warning_threshold_ratio=Decimal("0.8"),
            ),
        )
        assert result.dose_warning is not None
        assert result.dose_warning.threshold_ratio_bps == 8000
    finally:
        session.close()


def test_non_vfd_supply_consume_ignores_missing_vfd(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    _site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = uuid.uuid4()
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (
                    tenant_id, id, code, name, item_class, base_uom
                )
                VALUES (:tenant_id, :id, 'SUP-1', 'Supply', :item_class, 'ea')
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_SUPPLY,
            },
        )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id, quantity=Decimal("10"))

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        result = _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("2"),
                quantity_uom="ea",
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
            ),
        )
        assert result.vfd_id is None
        assert len(result.legs) == 1
    finally:
        session.close()


def test_revoked_vfd_blocks_before_ledger_write(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        revoked_at=datetime(2026, 5, 1, tzinfo=UTC),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        with pytest.raises(VfdNotApplicableError):
            _handler(session).handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=ConsumeInventoryCommand(
                    item_id=item_id,
                    bin_id=bin_id,
                    quantity=Decimal("10"),
                    quantity_uom="mg",
                    actor_user_id=actor_id,
                    occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                    vfd_id=vfd_id,
                ),
            )
        count = session.execute(
            text("SELECT count(*) FROM input_transaction WHERE movement_type = 'consumption'")
        ).scalar_one()
        assert count == 0
    finally:
        session.close()


def test_dose_uom_mismatch_rejected(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        with pytest.raises(DoseUomMismatchError):
            _handler(session).handle(
                context=auth_context_for(tenant_id=tenant_id),
                command=ConsumeInventoryCommand(
                    item_id=item_id,
                    bin_id=bin_id,
                    quantity=Decimal("10"),
                    quantity_uom="kg",
                    actor_user_id=actor_id,
                    occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                    vfd_id=vfd_id,
                ),
            )
    finally:
        session.close()


def test_vfd_immutable_except_revocation(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    site_id, _bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        dose_limit=Decimal("100"),
    )
    with pytest.raises((IntegrityError, DBAPIError)), db_engine.begin() as conn:
        conn.execute(
            text("UPDATE vfd SET dose_limit = 50 WHERE tenant_id = :t AND id = :id"),
            {"t": tenant_id, "id": vfd_id},
        )
    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE vfd SET revoked_at = :revoked WHERE tenant_id = :t AND id = :id"),
            {
                "t": tenant_id,
                "id": vfd_id,
                "revoked": datetime(2026, 6, 1, tzinfo=UTC),
            },
        )
        row = conn.execute(
            text("SELECT dose_limit, revoked_at IS NOT NULL AS revoked FROM vfd WHERE id = :id"),
            {"id": vfd_id},
        ).one()
    assert row.dose_limit == Decimal("100")
    assert row.revoked is True


def test_evidence_reconstruction_answers_authorization(db_engine: Engine) -> None:
    tenant_id = _insert_tenant(db_engine)
    actor_id = _insert_actor(db_engine, tenant_id=tenant_id)
    site_id, bin_id = _insert_site_bin(db_engine, tenant_id=tenant_id)
    item_id = _insert_medical_item(db_engine, tenant_id=tenant_id)
    group_id = _insert_group(db_engine, tenant_id=tenant_id, site_id=site_id)
    vfd_id = _insert_vfd(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        animal_group_id=group_id,
        dose_limit=Decimal("100"),
    )
    _seed_lot(db_engine, tenant_id=tenant_id, item_id=item_id, bin_id=bin_id)

    factory = sessionmaker(bind=db_engine)
    session = factory()
    try:
        consumed = _handler(session).handle(
            context=auth_context_for(tenant_id=tenant_id),
            command=ConsumeInventoryCommand(
                item_id=item_id,
                bin_id=bin_id,
                quantity=Decimal("12"),
                quantity_uom="mg",
                actor_user_id=actor_id,
                occurred_at=datetime(2026, 6, 1, tzinfo=UTC),
                vfd_id=vfd_id,
            ),
        )
        evidence = ReconstructVfdEvidenceHandler(
            query=SqlAlchemyVfdEvidenceQuery(session),
        ).handle(
            tenant_id=tenant_id,
            command=ReconstructVfdEvidenceCommand(vfd_id=vfd_id),
        )
        assert evidence.vfd_id == vfd_id
        assert evidence.net_consumed_dose == Decimal("12")
        assert evidence.legs[0].actor_user_id == actor_id
        assert evidence.legs[0].input_transaction_id == consumed.legs[0].input_transaction_id
        assert evidence.legs[0].vfd_version == 1
    finally:
        session.close()
