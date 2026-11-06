"""SQLAlchemy adapter: versioned purchase-request lifecycle."""

from __future__ import annotations

import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.purchase_request import (
    CancelPurchaseRequestRequest,
    ConvertPurchaseRequestRequest,
    CreatePurchaseRequestRequest,
    DecidePurchaseRequestRequest,
    PurchaseRequestLineSnapshot,
    PurchaseRequestSnapshot,
)
from piggies_vetpharma_track.domain.catalog.errors import (
    InventoryItemNotFoundError,
    ReferenceProductNotFoundError,
)
from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import InvalidCursorError
from piggies_vetpharma_track.domain.procurement.errors import (
    DuplicatePoNumberError,
    SupplierNotFoundError,
)
from piggies_vetpharma_track.domain.purchase_request import (
    STATUS_APPROVED,
    STATUS_CANCELLED,
    STATUS_CONVERTED,
    STATUS_DRAFT,
    STATUS_REJECTED,
    StaleVersionError,
    assert_can_approve,
    assert_can_cancel,
    assert_can_convert,
    assert_can_reject,
    next_version_after_decision,
)
from piggies_vetpharma_track.domain.purchase_request.errors import (
    PurchaseRequestLineInvalidError,
    PurchaseRequestNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.author_lookup import AuthorLabel, author_of, load_authors
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    InventoryItem,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from piggies_vetpharma_track.infrastructure.persistence.models.purchase_request import (
    PurchaseRequest,
    PurchaseRequestLine,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox


class SqlAlchemyPurchaseRequestRepository:
    """class SqlAlchemyPurchaseRequestRepository."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        request: CreatePurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot:
        """function create."""
        request_id = uuid.uuid4()
        note = (request.note or "").strip() or None
        row = PurchaseRequest(
            tenant_id=tenant_id,
            id=request_id,
            destination_site_id=request.destination_site_id,
            status=STATUS_DRAFT,
            version=1,
            note=note,
            requested_by_user_id=request.requested_by_user_id,
        )
        self._session.add(row)
        for line in request.lines:
            product = self._session.execute(
                select(ReferenceProduct).where(
                    ReferenceProduct.tenant_id == tenant_id,
                    ReferenceProduct.id == line.reference_product_id,
                    ReferenceProduct.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if product is None:
                raise ReferenceProductNotFoundError()
            qty_uom = product.base_uom.strip()
            if line.qty_uom is not None and line.qty_uom.strip() != qty_uom:
                raise PurchaseRequestLineInvalidError(
                    message="Request line UoM must match the product base unit",
                    details={
                        "reference_product_id": str(line.reference_product_id),
                        "qty_uom": line.qty_uom,
                        "base_uom": qty_uom,
                    },
                )
            self._session.add(
                PurchaseRequestLine(
                    tenant_id=tenant_id,
                    id=uuid.uuid4(),
                    purchase_request_id=request_id,
                    line_number=line.line_number,
                    reference_product_id=product.id,
                    item_id=None,
                    qty_requested=line.qty_requested,
                    qty_uom=qty_uom,
                )
            )
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="purchase_request.created",
            aggregate_type="purchase_request",
            aggregate_id=request_id,
            payload={"status": STATUS_DRAFT},
        )
        return self.get(tenant_id=tenant_id, request_id=request_id)

    def get(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
    ) -> PurchaseRequestSnapshot:
        """function get."""
        row = self._load(tenant_id=tenant_id, request_id=request_id, for_update=False)
        return self._to_snapshot(row)

    def list(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
        destination_site_ids: tuple[UUID, ...] | None = None,
    ) -> PageResult[PurchaseRequestSnapshot]:
        """List requests; ``destination_site_ids`` None = tenant-wide, () = empty."""
        if destination_site_ids is not None and len(destination_site_ids) == 0:
            return PageResult(items=(), next_cursor=None)
        limit = page.clamped_limit()
        statement = (
            select(PurchaseRequest)
            .where(PurchaseRequest.tenant_id == tenant_id)
            .options(selectinload(PurchaseRequest.lines))
        )
        if destination_site_ids is not None:
            statement = statement.where(PurchaseRequest.destination_site_id.in_(destination_site_ids))
        if status is not None:
            statement = statement.where(PurchaseRequest.status == status)
        if page.cursor is not None:
            try:
                parts = decode_cursor(page.cursor)
                cursor_created = datetime.fromisoformat(parts["created_at"])
                cursor_id = UUID(parts["id"])
            except (CursorDecodeError, KeyError, ValueError, TypeError) as exc:
                raise InvalidCursorError("invalid list cursor") from exc
            statement = statement.where(
                or_(
                    PurchaseRequest.created_at < cursor_created,
                    and_(
                        PurchaseRequest.created_at == cursor_created,
                        PurchaseRequest.id > cursor_id,
                    ),
                )
            )
        statement = statement.order_by(
            PurchaseRequest.created_at.desc(),
            PurchaseRequest.id.asc(),
        ).limit(limit + 1)
        rows = list(self._session.execute(statement).scalars().unique().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        authors = load_authors(
            self._session,
            tenant_id=tenant_id,
            user_ids=[row.requested_by_user_id for row in page_rows],
        )
        items = tuple(self._to_snapshot(row, authors) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"created_at": last.created_at.isoformat(), "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)

    def approve(
        self,
        *,
        tenant_id: UUID,
        request: DecidePurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot:
        """function approve."""
        row = self._load(tenant_id=tenant_id, request_id=request.request_id, for_update=True)
        assert_can_approve(
            current_status=row.status,
            current_version=row.version,
            expected_version=request.expected_version,
        )
        return self._apply_decision(
            row=row,
            tenant_id=tenant_id,
            new_status=STATUS_APPROVED,
            decided_at=request.decided_at,
            decided_by_user_id=request.decided_by_user_id,
            event_type="purchase_request.approved",
        )

    def reject(
        self,
        *,
        tenant_id: UUID,
        request: DecidePurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot:
        """function reject."""
        row = self._load(tenant_id=tenant_id, request_id=request.request_id, for_update=True)
        assert_can_reject(
            current_status=row.status,
            current_version=row.version,
            expected_version=request.expected_version,
        )
        return self._apply_decision(
            row=row,
            tenant_id=tenant_id,
            new_status=STATUS_REJECTED,
            decided_at=request.decided_at,
            decided_by_user_id=request.decided_by_user_id,
            event_type="purchase_request.rejected",
        )

    def cancel(
        self,
        *,
        tenant_id: UUID,
        request: CancelPurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot:
        """function cancel."""
        row = self._load(tenant_id=tenant_id, request_id=request.request_id, for_update=True)
        assert_can_cancel(
            current_status=row.status,
            current_version=row.version,
            expected_version=request.expected_version,
        )
        new_version = next_version_after_decision(current_version=row.version)
        result = self._session.execute(
            update(PurchaseRequest)
            .where(
                PurchaseRequest.tenant_id == tenant_id,
                PurchaseRequest.id == request.request_id,
                PurchaseRequest.version == request.expected_version,
            )
            .values(
                status=STATUS_CANCELLED,
                version=new_version,
                cancelled_at=request.cancelled_at,
                cancelled_by_user_id=request.cancelled_by_user_id,
            )
        )
        if int(getattr(result, "rowcount", 0) or 0) != 1:
            raise StaleVersionError(
                details={
                    "current_version": row.version,
                    "expected_version": request.expected_version,
                }
            )
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="purchase_request.cancelled",
            aggregate_type="purchase_request",
            aggregate_id=request.request_id,
            payload={"status": STATUS_CANCELLED},
        )
        return self.get(tenant_id=tenant_id, request_id=request.request_id)

    def convert_to_purchase_order(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        request: ConvertPurchaseRequestRequest,
    ) -> PurchaseRequestSnapshot:
        """function convert_to_purchase_order."""
        row = self._load(tenant_id=tenant_id, request_id=request.request_id, for_update=True)
        assert_can_convert(
            current_status=row.status,
            current_version=row.version,
            expected_version=request.expected_version,
        )
        supplier = self._session.execute(
            select(Supplier.id).where(
                Supplier.tenant_id == tenant_id,
                Supplier.id == request.supplier_id,
            )
        ).scalar_one_or_none()
        if supplier is None:
            raise SupplierNotFoundError()

        pricing_by_line = {p.line_number: p for p in request.line_pricing}
        lines = sorted(row.lines, key=lambda line: line.line_number)
        if not lines:
            raise PurchaseRequestNotFoundError(message="Purchase request has no lines")

        po_id = uuid.uuid4()
        invoice_ref = (request.supplier_invoice_ref or "").strip() or None
        po = PurchaseOrder(
            tenant_id=tenant_id,
            id=po_id,
            supplier_id=request.supplier_id,
            destination_site_id=row.destination_site_id,
            po_number=request.po_number.strip(),
            confirmed_at=None,
            cancelled_at=None,
            supplier_invoice_ref=invoice_ref,
            purchase_request_id=row.id,
            created_by_user_id=request.converted_by_user_id,
        )
        self._session.add(po)
        for line in lines:
            price = pricing_by_line.get(line.line_number)
            if price is None:
                raise PurchaseRequestLineInvalidError(
                    message="Missing pricing for request line",
                    details={"line_number": line.line_number},
                )
            item = self._session.execute(
                select(InventoryItem).where(
                    InventoryItem.tenant_id == tenant_id,
                    InventoryItem.id == price.item_id,
                    InventoryItem.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if item is None:
                raise InventoryItemNotFoundError()
            if item.reference_product_id != line.reference_product_id:
                raise PurchaseRequestLineInvalidError(
                    message="Chosen item does not match the requested product",
                    details={
                        "line_number": line.line_number,
                        "reference_product_id": str(line.reference_product_id),
                        "item_id": str(price.item_id),
                        "item_reference_product_id": str(item.reference_product_id)
                        if item.reference_product_id
                        else None,
                    },
                )
            if item.supplier_id is not None and item.supplier_id != request.supplier_id:
                raise PurchaseRequestLineInvalidError(
                    message="Chosen item does not belong to the purchase-order supplier",
                    details={
                        "line_number": line.line_number,
                        "item_id": str(price.item_id),
                        "item_supplier_id": str(item.supplier_id),
                        "supplier_id": str(request.supplier_id),
                    },
                )
            if item.base_uom.strip() != line.qty_uom.strip():
                raise PurchaseRequestLineInvalidError(
                    message="Chosen item base UoM must match the requested product UoM",
                    details={
                        "line_number": line.line_number,
                        "item_id": str(price.item_id),
                        "item_base_uom": item.base_uom,
                        "qty_uom": line.qty_uom,
                    },
                )
            self._session.add(
                PurchaseOrderLine(
                    tenant_id=tenant_id,
                    id=uuid.uuid4(),
                    purchase_order_id=po_id,
                    line_number=line.line_number,
                    item_id=item.id,
                    qty_ordered=line.qty_requested,
                    qty_uom=line.qty_uom,
                    unit_cost=price.unit_cost,
                    currency=price.currency.strip().upper(),
                    cancelled_at=None,
                )
            )

        new_version = next_version_after_decision(current_version=row.version)
        result = self._session.execute(
            update(PurchaseRequest)
            .where(
                PurchaseRequest.tenant_id == tenant_id,
                PurchaseRequest.id == request.request_id,
                PurchaseRequest.version == request.expected_version,
                PurchaseRequest.status == STATUS_APPROVED,
            )
            .values(
                status=STATUS_CONVERTED,
                version=new_version,
                converted_at=request.converted_at,
                converted_by_user_id=request.converted_by_user_id,
            )
        )
        if int(getattr(result, "rowcount", 0) or 0) != 1:
            raise StaleVersionError(
                details={
                    "current_version": row.version,
                    "expected_version": request.expected_version,
                }
            )
        try:
            self._session.flush()
        except IntegrityError as exc:
            message = str(exc.orig or exc).lower()
            if "po_number" in message or "uq_purchase_order" in message:
                raise DuplicatePoNumberError(details={"po_number": request.po_number}) from exc
            raise

        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="purchase_request.converted",
            aggregate_type="purchase_request",
            aggregate_id=request.request_id,
            payload={"status": STATUS_CONVERTED, "purchase_order_id": str(po_id)},
        )
        return self.get(tenant_id=tenant_id, request_id=request.request_id)

    def _apply_decision(
        self,
        *,
        row: PurchaseRequest,
        tenant_id: UUID,
        new_status: str,
        decided_at: datetime,
        decided_by_user_id: UUID,
        event_type: str,
    ) -> PurchaseRequestSnapshot:
        new_version = next_version_after_decision(current_version=row.version)
        result = self._session.execute(
            update(PurchaseRequest)
            .where(
                PurchaseRequest.tenant_id == tenant_id,
                PurchaseRequest.id == row.id,
                PurchaseRequest.version == row.version,
                PurchaseRequest.status == STATUS_DRAFT,
            )
            .values(
                status=new_status,
                version=new_version,
                decided_at=decided_at,
                decided_by_user_id=decided_by_user_id,
            )
        )
        if int(getattr(result, "rowcount", 0) or 0) != 1:
            raise StaleVersionError(
                details={
                    "current_version": row.version,
                    "expected_version": row.version,
                }
            )
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_type="purchase_request",
            aggregate_id=row.id,
            payload={"status": new_status},
        )
        return self.get(tenant_id=tenant_id, request_id=row.id)

    def _load(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
        for_update: bool,
    ) -> PurchaseRequest:
        statement = (
            select(PurchaseRequest)
            .where(
                PurchaseRequest.tenant_id == tenant_id,
                PurchaseRequest.id == request_id,
            )
            .options(selectinload(PurchaseRequest.lines))
        )
        if for_update:
            statement = statement.with_for_update()
        row = self._session.execute(statement).scalar_one_or_none()
        if row is None:
            raise PurchaseRequestNotFoundError()
        return row

    def _to_snapshot(
        self,
        row: PurchaseRequest,
        authors: dict[UUID, AuthorLabel] | None = None,
    ) -> PurchaseRequestSnapshot:
        po_id = self._session.execute(
            select(PurchaseOrder.id).where(
                PurchaseOrder.tenant_id == row.tenant_id,
                PurchaseOrder.purchase_request_id == row.id,
            )
        ).scalar_one_or_none()
        lines = tuple(
            PurchaseRequestLineSnapshot(
                line_id=line.id,
                line_number=line.line_number,
                reference_product_id=line.reference_product_id,
                item_id=line.item_id,
                qty_requested=line.qty_requested,
                qty_uom=line.qty_uom,
            )
            for line in sorted(row.lines, key=lambda item: item.line_number)
        )
        if authors is None:
            authors = load_authors(
                self._session,
                tenant_id=row.tenant_id,
                user_ids=[row.requested_by_user_id],
            )
        author = author_of(authors, row.requested_by_user_id)
        return PurchaseRequestSnapshot(
            id=row.id,
            destination_site_id=row.destination_site_id,
            status=row.status,
            version=row.version,
            note=row.note,
            requested_by_user_id=row.requested_by_user_id,
            decided_at=row.decided_at,
            decided_by_user_id=row.decided_by_user_id,
            cancelled_at=row.cancelled_at,
            cancelled_by_user_id=row.cancelled_by_user_id,
            converted_at=row.converted_at,
            converted_by_user_id=row.converted_by_user_id,
            purchase_order_id=po_id,
            lines=lines,
            created_at=row.created_at,
            author_email=None if author is None else author[0],
            author_display_name=None if author is None else author[1],
        )
