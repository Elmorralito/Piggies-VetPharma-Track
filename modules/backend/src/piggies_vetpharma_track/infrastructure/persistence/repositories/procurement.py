"""SQLAlchemy adapter: suppliers and purchase orders (FR-3.1 / FR-3.3)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.procurement import (
    CreatePurchaseOrderRequest,
    CreateSupplierRequest,
    PurchaseOrderDetail,
    PurchaseOrderLineSnapshot,
    PurchaseOrderSummary,
    SupplierSnapshot,
    UpdateSupplierRequest,
)
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.domain.procurement.errors import (
    DuplicatePoNumberError,
    DuplicateSupplierCodeError,
    PurchaseOrderAlreadyCancelledError,
    PurchaseOrderAlreadyConfirmedError,
    PurchaseOrderCancelConflictError,
    PurchaseOrderLineNotFoundError,
    PurchaseOrderNotFoundError,
    SupplierNotFoundError,
)
from piggies_vetpharma_track.domain.procurement.purchase_order import (
    PurchaseOrderLineReceiptView,
    derive_line_receiving_status,
    derive_po_header_status,
)
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)


def _supplier_snapshot(row: Supplier) -> SupplierSnapshot:
    return SupplierSnapshot(
        id=row.id,
        code=row.code,
        name=row.name,
        is_active=row.is_active,
    )


def _line_qty_received(line: PurchaseOrderLine) -> Decimal:
    total = Decimal("0")
    for receipt in line.receipts:
        total += receipt.quantity
    return total


def _line_snapshot(line: PurchaseOrderLine) -> PurchaseOrderLineSnapshot:
    qty_received = _line_qty_received(line)
    return PurchaseOrderLineSnapshot(
        line_id=line.id,
        line_number=line.line_number,
        item_id=line.item_id,
        qty_ordered=line.qty_ordered,
        qty_uom=line.qty_uom,
        unit_cost=line.unit_cost,
        currency=line.currency,
        qty_received=qty_received,
        line_status=derive_line_receiving_status(
            qty_ordered=line.qty_ordered,
            qty_received=qty_received,
            cancelled_at=line.cancelled_at,
        ),
        cancelled_at=line.cancelled_at,
    )


def _po_detail(po: PurchaseOrder) -> PurchaseOrderDetail:
    line_views = tuple(
        PurchaseOrderLineReceiptView(
            qty_ordered=line.qty_ordered,
            qty_received=_line_qty_received(line),
            cancelled_at=line.cancelled_at,
        )
        for line in po.lines
    )
    return PurchaseOrderDetail(
        id=po.id,
        supplier_id=po.supplier_id,
        destination_site_id=po.destination_site_id,
        po_number=po.po_number,
        confirmed_at=po.confirmed_at,
        status=derive_po_header_status(
            confirmed_at=po.confirmed_at,
            lines=line_views,
            cancelled_at=po.cancelled_at,
        ),
        lines=tuple(_line_snapshot(line) for line in sorted(po.lines, key=lambda row: row.line_number)),
        supplier_invoice_ref=po.supplier_invoice_ref,
        cancelled_at=po.cancelled_at,
        purchase_request_id=po.purchase_request_id,
    )


def _po_summary(po: PurchaseOrder) -> PurchaseOrderSummary:
    line_views = tuple(
        PurchaseOrderLineReceiptView(
            qty_ordered=line.qty_ordered,
            qty_received=_line_qty_received(line),
            cancelled_at=line.cancelled_at,
        )
        for line in po.lines
    )
    return PurchaseOrderSummary(
        id=po.id,
        supplier_id=po.supplier_id,
        destination_site_id=po.destination_site_id,
        po_number=po.po_number,
        confirmed_at=po.confirmed_at,
        status=derive_po_header_status(
            confirmed_at=po.confirmed_at,
            lines=line_views,
            cancelled_at=po.cancelled_at,
        ),
        supplier_invoice_ref=po.supplier_invoice_ref,
        cancelled_at=po.cancelled_at,
        purchase_request_id=po.purchase_request_id,
    )


class SqlAlchemyProcurementRepository:
    """Tenant-scoped supplier and purchase-order reads/writes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_suppliers(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[SupplierSnapshot]:
        """function list_suppliers."""
        limit = page.clamped_limit()
        statement = select(Supplier).where(Supplier.tenant_id == tenant_id)
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_code = parts["code"]
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    Supplier.code > cursor_code,
                    and_(Supplier.code == cursor_code, Supplier.id > cursor_id),
                )
            )
        statement = statement.order_by(Supplier.code.asc(), Supplier.id.asc()).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = tuple(_supplier_snapshot(row) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"code": last.code, "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)

    def create_supplier(
        self,
        *,
        tenant_id: UUID,
        request: CreateSupplierRequest,
    ) -> SupplierSnapshot:
        """function create_supplier."""
        row = Supplier(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=request.code.strip(),
            name=request.name.strip(),
            is_active=True,
            created_by_user_id=request.created_by_user_id,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateSupplierCodeError(details={"code": request.code}) from exc
        return _supplier_snapshot(row)

    def update_supplier(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        request: UpdateSupplierRequest,
    ) -> SupplierSnapshot:
        """function update_supplier."""
        row = self._session.execute(
            select(Supplier).where(
                Supplier.tenant_id == tenant_id,
                Supplier.id == supplier_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise SupplierNotFoundError()
        if request.name is not None:
            row.name = request.name.strip()
        if request.is_active is not None:
            row.is_active = request.is_active
            if request.is_active:
                row.deleted_at = None
            elif row.deleted_at is None:
                row.deleted_at = datetime.now(tz=UTC)
        self._session.flush()
        return _supplier_snapshot(row)

    def list_purchase_orders(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[PurchaseOrderSummary]:
        """function list_purchase_orders."""
        limit = page.clamped_limit()
        statement = (
            select(PurchaseOrder)
            .where(PurchaseOrder.tenant_id == tenant_id)
            .options(
                selectinload(PurchaseOrder.lines).selectinload(PurchaseOrderLine.receipts),
            )
        )
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_po = parts["po_number"]
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    PurchaseOrder.po_number > cursor_po,
                    and_(PurchaseOrder.po_number == cursor_po, PurchaseOrder.id > cursor_id),
                )
            )
        statement = statement.order_by(PurchaseOrder.po_number.asc(), PurchaseOrder.id.asc()).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().unique().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = tuple(_po_summary(row) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"po_number": last.po_number, "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)

    def get_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
    ) -> PurchaseOrderDetail:
        """function get_purchase_order."""
        po = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        if po is None:
            raise PurchaseOrderNotFoundError()
        return _po_detail(po)

    def create_purchase_order(
        self,
        *,
        tenant_id: UUID,
        request: CreatePurchaseOrderRequest,
    ) -> PurchaseOrderDetail:
        """function create_purchase_order."""
        supplier = self._session.execute(
            select(Supplier.id).where(
                Supplier.tenant_id == tenant_id,
                Supplier.id == request.supplier_id,
            )
        ).scalar_one_or_none()
        if supplier is None:
            raise SupplierNotFoundError()

        po_id = uuid.uuid4()
        invoice_ref = (request.supplier_invoice_ref or "").strip() or None
        po = PurchaseOrder(
            tenant_id=tenant_id,
            id=po_id,
            supplier_id=request.supplier_id,
            destination_site_id=request.destination_site_id,
            po_number=request.po_number.strip(),
            confirmed_at=None,
            supplier_invoice_ref=invoice_ref,
            created_by_user_id=request.created_by_user_id,
        )
        self._session.add(po)
        for line in request.lines:
            self._session.add(
                PurchaseOrderLine(
                    tenant_id=tenant_id,
                    id=uuid.uuid4(),
                    purchase_order_id=po_id,
                    line_number=line.line_number,
                    item_id=line.item_id,
                    qty_ordered=line.qty_ordered,
                    qty_uom=line.qty_uom.strip(),
                    unit_cost=line.unit_cost,
                    currency=line.currency.strip().upper(),
                    cancelled_at=None,
                )
            )
        try:
            self._session.flush()
        except IntegrityError as exc:
            message = str(exc.orig or exc).lower()
            if "po_number" in message or "uq_purchase_order" in message:
                raise DuplicatePoNumberError(details={"po_number": request.po_number}) from exc
            raise

        loaded = self._load_po(tenant_id=tenant_id, purchase_order_id=po_id)
        assert loaded is not None
        return _po_detail(loaded)

    def update_draft_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        supplier_invoice_ref: str | None,
    ) -> PurchaseOrderDetail:
        """function update_draft_purchase_order."""
        po = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.confirmed_at is not None:
            raise PurchaseOrderAlreadyConfirmedError(
                "Confirmed purchase orders cannot be updated in place",
            )
        if po.cancelled_at is not None:
            raise PurchaseOrderAlreadyCancelledError()
        po.supplier_invoice_ref = (supplier_invoice_ref or "").strip() or None
        self._session.flush()
        loaded = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        assert loaded is not None
        return _po_detail(loaded)

    def confirm_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        confirmed_at: datetime,
    ) -> PurchaseOrderDetail:
        """function confirm_purchase_order."""
        po = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.confirmed_at is not None:
            raise PurchaseOrderAlreadyConfirmedError()
        po.confirmed_at = confirmed_at
        self._session.flush()
        return _po_detail(po)

    def cancel_purchase_order_line(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        line_id: UUID,
        cancelled_at: datetime,
    ) -> PurchaseOrderDetail:
        """function cancel_purchase_order_line."""
        po = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        if po is None:
            raise PurchaseOrderNotFoundError()
        line = next((row for row in po.lines if row.id == line_id), None)
        if line is None:
            raise PurchaseOrderLineNotFoundError()
        if line.cancelled_at is None:
            line.cancelled_at = cancelled_at
            self._session.flush()
        return _po_detail(po)

    def cancel_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        cancelled_at: datetime,
    ) -> PurchaseOrderDetail:
        """function cancel_purchase_order."""
        po = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        if po is None:
            raise PurchaseOrderNotFoundError()
        if po.cancelled_at is not None:
            raise PurchaseOrderAlreadyCancelledError()
        for line in po.lines:
            if _line_qty_received(line) > 0:
                raise PurchaseOrderCancelConflictError(
                    details={"purchase_order_id": str(purchase_order_id)},
                )
        po.cancelled_at = cancelled_at
        for line in po.lines:
            if line.cancelled_at is None:
                line.cancelled_at = cancelled_at
        self._session.flush()
        return _po_detail(po)

    def _load_po(self, *, tenant_id: UUID, purchase_order_id: UUID) -> PurchaseOrder | None:
        return self._session.execute(
            select(PurchaseOrder)
            .where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.id == purchase_order_id,
            )
            .options(
                selectinload(PurchaseOrder.lines).selectinload(PurchaseOrderLine.receipts),
            )
        ).scalar_one_or_none()
