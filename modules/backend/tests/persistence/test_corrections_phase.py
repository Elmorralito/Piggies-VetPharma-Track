"""Audited PO line + transfer corrections (phases 2–3)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.purchase_order_line_metadata_correction import (
    CorrectPurchaseOrderLineRequest,
)
from piggies_vetpharma_track.application.ports.purchase_order_metadata_correction import (
    RestorePurchaseOrderRequest,
    SoftDeletePurchaseOrderRequest,
)
from piggies_vetpharma_track.application.ports.stock_transfer_metadata_correction import (
    CorrectStockTransferMetadataRequest,
    TransferCorrectionSearchQuery,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.catalog.errors import InventoryItemNotFoundError
from piggies_vetpharma_track.domain.procurement.errors import (
    PurchaseOrderAlreadyCancelledError,
    PurchaseOrderCancelConflictError,
    PurchaseOrderLineItemLockedError,
    PurchaseOrderMetadataNoopError,
    PurchaseOrderNotCancelledError,
)
from piggies_vetpharma_track.domain.transfers import STATUS_COMPLETED, STATUS_INITIATED
from piggies_vetpharma_track.domain.transfers.errors import TransferStateConflictError
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_line_metadata_correction import (
    SqlAlchemyPurchaseOrderLineCorrectionReader,
    SqlAlchemyPurchaseOrderLineMetadataCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_metadata_correction import (
    SqlAlchemyPurchaseOrderMetadataCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_transfer_metadata_correction import (
    SqlAlchemyStockTransferMetadataCorrectionQuery,
    SqlAlchemyStockTransferMetadataCorrector,
)


def _tenant(engine: Engine) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": tenant_id, "name": "Corr", "slug": f"corr-{tenant_id.hex[:8]}"},
        )
    return tenant_id


def _site_with_two_bins(engine: Engine, *, tenant_id: uuid.UUID, code: str) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    site_id, barn_id, pen_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    bin_a, bin_b = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :code)"),
            {"tenant_id": tenant_id, "id": site_id, "code": code},
        )
        conn.execute(
            text(
                "INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:tenant_id, :id, :site_id, 'B', 'Barn')"
            ),
            {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:tenant_id, :id, :barn_id, 'P', 'Pen')"),
            {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'SRC', 'Source')"
            ),
            {"tenant_id": tenant_id, "id": bin_a, "pen_id": pen_id},
        )
        conn.execute(
            text(
                "INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:tenant_id, :id, :pen_id, 'DST', 'Dest')"
            ),
            {"tenant_id": tenant_id, "id": bin_b, "pen_id": pen_id},
        )
    return site_id, bin_a, bin_b


def _item(engine: Engine, *, tenant_id: uuid.UUID, code: str) -> uuid.UUID:
    item_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
                VALUES (:tenant_id, :id, :code, :code, :item_class, 'ea')
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "code": code,
                "item_class": ITEM_CLASS_SUPPLY,
            },
        )
    return item_id


def _supplier(engine: Engine, *, tenant_id: uuid.UUID) -> uuid.UUID:
    supplier_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO supplier (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'SUP', 'Supplier')"),
            {"tenant_id": tenant_id, "id": supplier_id},
        )
    return supplier_id


def _po_with_line(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
    supplier_id: uuid.UUID,
    item_id: uuid.UUID,
    recv_bin_id: uuid.UUID | None = None,
    with_receipt: bool = False,
) -> tuple[uuid.UUID, uuid.UUID]:
    po_id = uuid.uuid4()
    line_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO purchase_order (
                    tenant_id, id, supplier_id, destination_site_id, po_number, confirmed_at
                )
                VALUES (
                    :tenant_id, :id, :supplier_id, :site_id, :po_number, :confirmed_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": po_id,
                "supplier_id": supplier_id,
                "site_id": site_id,
                "po_number": f"PO-{po_id.hex[:8]}",
                "confirmed_at": datetime(2026, 1, 2, tzinfo=UTC),
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO purchase_order_line (
                    tenant_id, id, purchase_order_id, line_number, item_id,
                    qty_ordered, qty_uom, unit_cost, currency
                )
                VALUES (
                    :tenant_id, :id, :po_id, 1, :item_id,
                    10, 'ea', 1.5, 'USD'
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": line_id,
                "po_id": po_id,
                "item_id": item_id,
            },
        )
        if with_receipt:
            assert recv_bin_id is not None
            lot_id = uuid.uuid4()
            received_at = datetime(2026, 1, 3, tzinfo=UTC)
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_lot (
                        tenant_id, id, item_id, bin_id, lot_code, received_at
                    )
                    VALUES (
                        :tenant_id, :id, :item_id, :bin_id, 'L1', :received_at
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": lot_id,
                    "item_id": item_id,
                    "bin_id": recv_bin_id,
                    "received_at": received_at,
                },
            )
            conn.execute(
                text(
                    """
                    INSERT INTO purchase_order_line_receipt (
                        tenant_id, id, purchase_order_line_id, inventory_lot_id,
                        quantity, qty_uom, unit_cost, currency, received_at
                    )
                    VALUES (
                        :tenant_id, :id, :line_id, :lot_id,
                        2, 'ea', 1.5, 'USD', :received_at
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": uuid.uuid4(),
                    "line_id": line_id,
                    "lot_id": lot_id,
                    "received_at": received_at,
                },
            )
    return po_id, line_id


def _insert_transfer(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    source_bin_id: uuid.UUID,
    dest_bin_id: uuid.UUID,
    status: str,
    quantity: Decimal = Decimal("5"),
) -> uuid.UUID:
    transfer_id = uuid.uuid4()
    lot_id = uuid.uuid4()
    initiated = datetime(2026, 2, 1, 10, 0, tzinfo=UTC)
    completed = initiated + timedelta(hours=2)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO inventory_lot (
                    tenant_id, id, item_id, bin_id, lot_code, received_at
                )
                VALUES (
                    :tenant_id, :id, :item_id, :bin_id, :lot_code, :received_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": lot_id,
                "item_id": item_id,
                "bin_id": source_bin_id,
                "lot_code": f"XL-{transfer_id.hex[:6]}",
                "received_at": initiated - timedelta(days=1),
            },
        )
        outbound_id = inbound_id = None
        completed_at = None
        if status == STATUS_COMPLETED:
            outbound_id = uuid.uuid4()
            inbound_id = uuid.uuid4()
            completed_at = completed
            for txn_id, bin_id, qty, movement in (
                (outbound_id, source_bin_id, -quantity, "transfer_out"),
                (inbound_id, dest_bin_id, quantity, "transfer_in"),
            ):
                conn.execute(
                    text(
                        """
                        INSERT INTO input_transaction (
                            tenant_id, id, item_id, bin_id, lot_id, movement_type,
                            quantity, quantity_uom, occurred_at
                        )
                        VALUES (
                            :tenant_id, :id, :item_id, :bin_id, :lot_id, :movement,
                            :quantity, 'ea', :occurred_at
                        )
                        """
                    ),
                    {
                        "tenant_id": tenant_id,
                        "id": txn_id,
                        "item_id": item_id,
                        "bin_id": bin_id,
                        "lot_id": lot_id,
                        "movement": movement,
                        "quantity": qty,
                        "occurred_at": completed,
                    },
                )
        conn.execute(
            text(
                """
                INSERT INTO stock_transfer (
                    tenant_id, id, status, item_id, lot_id,
                    source_bin_id, destination_bin_id, quantity, quantity_uom,
                    outbound_transaction_id, inbound_transaction_id,
                    initiated_at, completed_at
                )
                VALUES (
                    :tenant_id, :id, :status, :item_id, :lot_id,
                    :source_bin_id, :dest_bin_id, :quantity, 'ea',
                    :outbound_id, :inbound_id,
                    :initiated_at, :completed_at
                )
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": transfer_id,
                "status": status,
                "item_id": item_id,
                "lot_id": lot_id,
                "source_bin_id": source_bin_id,
                "dest_bin_id": dest_bin_id,
                "quantity": quantity,
                "outbound_id": outbound_id,
                "inbound_id": inbound_id,
                "initiated_at": initiated,
                "completed_at": completed_at,
            },
        )
    return transfer_id


def test_po_line_substitute_item_when_unreceived(db_engine: Engine) -> None:
    tenant_id = _tenant(db_engine)
    site_id, bin_a, _bin_b = _site_with_two_bins(db_engine, tenant_id=tenant_id, code="SA")
    supplier_id = _supplier(db_engine, tenant_id=tenant_id)
    item_a = _item(db_engine, tenant_id=tenant_id, code="A")
    item_b = _item(db_engine, tenant_id=tenant_id, code="B")
    po_id, line_id = _po_with_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_a,
        recv_bin_id=bin_a,
    )

    session = sessionmaker(bind=db_engine, expire_on_commit=False)()
    try:
        reader = SqlAlchemyPurchaseOrderLineCorrectionReader(session)
        views = reader.list_lines_for_purchase_order(tenant_id=tenant_id, purchase_order_id=po_id)
        assert views[0].can_substitute_item is True

        result = SqlAlchemyPurchaseOrderLineMetadataCorrector(session).correct(
            tenant_id=tenant_id,
            actor_user_id=None,
            request=CorrectPurchaseOrderLineRequest(
                purchase_order_line_id=line_id,
                reason="wrong catalog mapping",
                qty_ordered=None,
                unit_cost=None,
                currency=None,
                qty_uom=None,
                item_id=item_b,
                cancel_line=False,
                fields=frozenset({"item_id"}),
            ),
        )
        session.commit()
        assert "item_id" in result.fields_changed
        refreshed = reader.list_lines_for_purchase_order(tenant_id=tenant_id, purchase_order_id=po_id)
        assert refreshed[0].item_id == item_b
    finally:
        session.close()


def test_po_line_substitute_blocked_after_receipt(db_engine: Engine) -> None:
    tenant_id = _tenant(db_engine)
    site_id, bin_a, _bin_b = _site_with_two_bins(db_engine, tenant_id=tenant_id, code="SA")
    supplier_id = _supplier(db_engine, tenant_id=tenant_id)
    item_a = _item(db_engine, tenant_id=tenant_id, code="A")
    item_b = _item(db_engine, tenant_id=tenant_id, code="B")
    po_id, line_id = _po_with_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_a,
        recv_bin_id=bin_a,
        with_receipt=True,
    )

    session = sessionmaker(bind=db_engine, expire_on_commit=False)()
    try:
        views = SqlAlchemyPurchaseOrderLineCorrectionReader(session).list_lines_for_purchase_order(
            tenant_id=tenant_id,
            purchase_order_id=po_id,
        )
        assert views[0].can_substitute_item is False
        with pytest.raises(PurchaseOrderLineItemLockedError):
            SqlAlchemyPurchaseOrderLineMetadataCorrector(session).correct(
                tenant_id=tenant_id,
                actor_user_id=None,
                request=CorrectPurchaseOrderLineRequest(
                    purchase_order_line_id=line_id,
                    reason="too late",
                    qty_ordered=None,
                    unit_cost=None,
                    currency=None,
                    qty_uom=None,
                    item_id=item_b,
                    cancel_line=False,
                    fields=frozenset({"item_id"}),
                ),
            )
    finally:
        session.close()


def test_po_line_substitute_rejects_missing_item(db_engine: Engine) -> None:
    tenant_id = _tenant(db_engine)
    site_id, bin_a, _bin_b = _site_with_two_bins(db_engine, tenant_id=tenant_id, code="SA")
    supplier_id = _supplier(db_engine, tenant_id=tenant_id)
    item_a = _item(db_engine, tenant_id=tenant_id, code="A")
    _po_id, line_id = _po_with_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_a,
        recv_bin_id=bin_a,
    )
    session = sessionmaker(bind=db_engine, expire_on_commit=False)()
    try:
        with pytest.raises(InventoryItemNotFoundError):
            SqlAlchemyPurchaseOrderLineMetadataCorrector(session).correct(
                tenant_id=tenant_id,
                actor_user_id=None,
                request=CorrectPurchaseOrderLineRequest(
                    purchase_order_line_id=line_id,
                    reason="ghost item",
                    qty_ordered=None,
                    unit_cost=None,
                    currency=None,
                    qty_uom=None,
                    item_id=uuid.uuid4(),
                    cancel_line=False,
                    fields=frozenset({"item_id"}),
                ),
            )
    finally:
        session.close()


def test_transfer_search_scopes_to_sites(db_engine: Engine) -> None:
    tenant_id = _tenant(db_engine)
    site_a, bin_a_src, bin_a_dst = _site_with_two_bins(db_engine, tenant_id=tenant_id, code="SA")
    site_b, bin_b_src, bin_b_dst = _site_with_two_bins(db_engine, tenant_id=tenant_id, code="SB")
    item_id = _item(db_engine, tenant_id=tenant_id, code="T")
    xfer_a = _insert_transfer(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        source_bin_id=bin_a_src,
        dest_bin_id=bin_a_dst,
        status=STATUS_INITIATED,
    )
    xfer_b = _insert_transfer(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        source_bin_id=bin_b_src,
        dest_bin_id=bin_b_dst,
        status=STATUS_INITIATED,
    )

    session = sessionmaker(bind=db_engine, expire_on_commit=False)()
    try:
        query = SqlAlchemyStockTransferMetadataCorrectionQuery(session)
        only_a = query.search(
            tenant_id=tenant_id,
            query=TransferCorrectionSearchQuery(q="initiated", site_ids=(site_a,), limit=20),
        )
        ids_a = {hit.transfer_id for hit in only_a}
        assert xfer_a in ids_a
        assert xfer_b not in ids_a
        assert site_b  # used for isolation

        both = query.search(
            tenant_id=tenant_id,
            query=TransferCorrectionSearchQuery(q="initiated", site_ids=None, limit=20),
        )
        ids_both = {hit.transfer_id for hit in both}
        assert xfer_a in ids_both and xfer_b in ids_both
    finally:
        session.close()


def test_completed_transfer_allows_time_correction_not_quantity(db_engine: Engine) -> None:
    tenant_id = _tenant(db_engine)
    _site_id, bin_src, bin_dst = _site_with_two_bins(db_engine, tenant_id=tenant_id, code="SC")
    item_id = _item(db_engine, tenant_id=tenant_id, code="C")
    transfer_id = _insert_transfer(
        db_engine,
        tenant_id=tenant_id,
        item_id=item_id,
        source_bin_id=bin_src,
        dest_bin_id=bin_dst,
        status=STATUS_COMPLETED,
    )

    session = sessionmaker(bind=db_engine, expire_on_commit=False)()
    try:
        hits = SqlAlchemyStockTransferMetadataCorrectionQuery(session).search(
            tenant_id=tenant_id,
            query=TransferCorrectionSearchQuery(q=str(transfer_id), site_ids=None, limit=5),
        )
        assert len(hits) == 1
        assert hits[0].can_edit_header is False
        assert hits[0].can_edit_completed_times is True
        assert hits[0].completed_at is not None

        corrector = SqlAlchemyStockTransferMetadataCorrector(session)
        with pytest.raises(TransferStateConflictError):
            corrector.correct(
                tenant_id=tenant_id,
                actor_user_id=None,
                request=CorrectStockTransferMetadataRequest(
                    transfer_id=transfer_id,
                    reason="cannot change qty",
                    destination_bin_id=None,
                    initiated_at=None,
                    completed_at=None,
                    quantity=Decimal("9"),
                    fields=frozenset({"quantity"}),
                ),
            )

        new_completed = hits[0].completed_at + timedelta(minutes=15)
        result = corrector.correct(
            tenant_id=tenant_id,
            actor_user_id=None,
            request=CorrectStockTransferMetadataRequest(
                transfer_id=transfer_id,
                reason="clock skew fix",
                destination_bin_id=None,
                initiated_at=None,
                completed_at=new_completed,
                quantity=None,
                fields=frozenset({"completed_at"}),
            ),
        )
        session.commit()
        assert result.fields_changed == ("completed_at",)

        with pytest.raises(PurchaseOrderMetadataNoopError):
            corrector.correct(
                tenant_id=tenant_id,
                actor_user_id=None,
                request=CorrectStockTransferMetadataRequest(
                    transfer_id=transfer_id,
                    reason="noop again",
                    destination_bin_id=None,
                    initiated_at=None,
                    completed_at=new_completed,
                    quantity=None,
                    fields=frozenset({"completed_at"}),
                ),
            )
    finally:
        session.close()


def test_po_soft_delete_and_restore_are_audited(db_engine: Engine) -> None:
    tenant_id = _tenant(db_engine)
    site_id, bin_a, _bin_b = _site_with_two_bins(db_engine, tenant_id=tenant_id, code="HQ")
    supplier_id = _supplier(db_engine, tenant_id=tenant_id)
    item_id = _item(db_engine, tenant_id=tenant_id, code="ITEM-LIFE")
    po_id, line_id = _po_with_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_id,
    )
    po_recv, _line_recv = _po_with_line(
        db_engine,
        tenant_id=tenant_id,
        site_id=site_id,
        supplier_id=supplier_id,
        item_id=item_id,
        recv_bin_id=bin_a,
        with_receipt=True,
    )

    session = sessionmaker(bind=db_engine)()
    try:
        corrector = SqlAlchemyPurchaseOrderMetadataCorrector(session)
        with pytest.raises(PurchaseOrderCancelConflictError):
            corrector.soft_delete(
                tenant_id=tenant_id,
                actor_user_id=None,
                request=SoftDeletePurchaseOrderRequest(
                    purchase_order_id=po_recv,
                    reason="should fail with receipts",
                ),
            )

        deleted = corrector.soft_delete(
            tenant_id=tenant_id,
            actor_user_id=None,
            request=SoftDeletePurchaseOrderRequest(
                purchase_order_id=po_id,
                reason="entered by mistake",
            ),
        )
        session.commit()
        assert "cancelled_at" in deleted.fields_changed

        with pytest.raises(PurchaseOrderAlreadyCancelledError):
            corrector.soft_delete(
                tenant_id=tenant_id,
                actor_user_id=None,
                request=SoftDeletePurchaseOrderRequest(
                    purchase_order_id=po_id,
                    reason="already gone",
                ),
            )

        restored = corrector.restore(
            tenant_id=tenant_id,
            actor_user_id=None,
            request=RestorePurchaseOrderRequest(
                purchase_order_id=po_id,
                reason="still needed",
            ),
        )
        session.commit()
        assert "cancelled_at" in restored.fields_changed
        assert "lines_restored" in restored.fields_changed

        row = session.execute(
            text(
                """
                SELECT po.cancelled_at, pol.cancelled_at
                FROM purchase_order po
                JOIN purchase_order_line pol ON pol.purchase_order_id = po.id
                WHERE po.tenant_id = :t AND po.id = :po AND pol.id = :line
                """
            ),
            {"t": tenant_id, "po": po_id, "line": line_id},
        ).one()
        assert row[0] is None
        assert row[1] is None

        with pytest.raises(PurchaseOrderNotCancelledError):
            corrector.restore(
                tenant_id=tenant_id,
                actor_user_id=None,
                request=RestorePurchaseOrderRequest(
                    purchase_order_id=po_id,
                    reason="not cancelled",
                ),
            )

        # Pre-cancelled line (different timestamp) must still clear on restore.
        earlier = datetime(2026, 1, 1, tzinfo=UTC)
        session.execute(
            text(
                """
                UPDATE purchase_order_line
                SET cancelled_at = :when
                WHERE tenant_id = :t AND id = :line
                """
            ),
            {"t": tenant_id, "line": line_id, "when": earlier},
        )
        session.commit()
        deleted_pre = corrector.soft_delete(
            tenant_id=tenant_id,
            actor_user_id=None,
            request=SoftDeletePurchaseOrderRequest(
                purchase_order_id=po_id,
                reason="header after line cancel",
            ),
        )
        session.commit()
        assert "lines_cancelled" in deleted_pre.fields_changed
        restored_pre = corrector.restore(
            tenant_id=tenant_id,
            actor_user_id=None,
            request=RestorePurchaseOrderRequest(
                purchase_order_id=po_id,
                reason="bring back after pre-cancel",
            ),
        )
        session.commit()
        assert "lines_restored" in restored_pre.fields_changed
        row2 = session.execute(
            text(
                """
                SELECT po.cancelled_at, pol.cancelled_at
                FROM purchase_order po
                JOIN purchase_order_line pol ON pol.purchase_order_id = po.id
                WHERE po.tenant_id = :t AND po.id = :po AND pol.id = :line
                """
            ),
            {"t": tenant_id, "po": po_id, "line": line_id},
        ).one()
        assert row2[0] is None
        assert row2[1] is None

        audits = session.execute(
            text(
                """
                SELECT fields_changed::text
                FROM purchase_order_metadata_correction
                WHERE tenant_id = :t AND purchase_order_id = :po
                ORDER BY created_at
                """
            ),
            {"t": tenant_id, "po": po_id},
        ).all()
        assert len(audits) >= 4
        assert "cancelled_at" in audits[0][0]
        assert "cancelled_at" in audits[1][0]
    finally:
        session.close()
