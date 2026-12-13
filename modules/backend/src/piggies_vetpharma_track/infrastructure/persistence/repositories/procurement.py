"""SQLAlchemy adapter: suppliers and purchase orders (FR-3.1 / FR-3.3)."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, delete, func, inspect, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, selectinload

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult
from piggies_vetpharma_track.application.ports.procurement import (
    CreatePurchaseOrderRequest,
    CreateSupplierRequest,
    PurchaseOrderDetail,
    PurchaseOrderLineAnchor,
    PurchaseOrderLineInput,
    PurchaseOrderLineReceiptSnapshot,
    PurchaseOrderLineSnapshot,
    PurchaseOrderSummary,
    SupplierContactRecord,
    SupplierIdentifierTypeRecord,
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
    DuplicateSupplierIdentifierTypeError,
    InactiveSupplierIdentifierTypeError,
    PurchaseOrderAlreadyCancelledError,
    PurchaseOrderAlreadyConfirmedError,
    PurchaseOrderCancelConflictError,
    PurchaseOrderLineNotFoundError,
    PurchaseOrderNotFoundError,
    SupplierInUseError,
    SupplierNotFoundError,
    UnknownSupplierIdentifierTypeError,
)
from piggies_vetpharma_track.domain.procurement.identifier_type import assert_identification_number
from piggies_vetpharma_track.domain.procurement.purchase_order import (
    PurchaseOrderLineReceiptView,
    derive_line_receiving_status,
    derive_po_header_status,
)
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    DEFAULT_TOTAL_FORMULA,
    ReceiptTotalFormula,
)
from piggies_vetpharma_track.infrastructure.persistence.author_lookup import author_of, load_authors
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.custom_code import EntityCustomCode
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineReceipt,
    Supplier,
    SupplierContact,
    SupplierIdentifierType,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptDocumentBundle,
    ReceiptImport,
)


def _duplicate_supplier_code(exc: IntegrityError) -> bool:
    diag = getattr(exc.orig, "diag", None)
    name = getattr(diag, "constraint_name", None) if diag is not None else None
    if not name:
        return True
    return bool(name == "uq_supplier_tenant_id_code")


def _contact_record(contact: SupplierContact) -> SupplierContactRecord:
    return SupplierContactRecord(
        name=contact.name,
        phone=contact.phone,
        email=contact.email,
        webpage=contact.webpage,
        is_primary=contact.is_primary,
    )


def _same_contacts(row: Supplier, contacts: tuple[SupplierContactRecord, ...]) -> bool:
    existing = sorted(row.contacts, key=lambda item: item.sort_order)
    if len(existing) != len(contacts):
        return False
    return all(_contact_record(current) == new for current, new in zip(existing, contacts, strict=True))


def _identifier_type_record(row: SupplierIdentifierType) -> SupplierIdentifierTypeRecord:
    return SupplierIdentifierTypeRecord(
        id=row.id,
        code=row.code,
        name=row.name,
        data_type=row.data_type,
        is_active=row.is_active,
        name_es=row.name_es,
    )


def _supplier_snapshot(
    row: Supplier,
    *,
    include_profile: bool,
    authors: dict[UUID, tuple[str, str]] | None = None,
) -> SupplierSnapshot:
    contacts = (
        tuple(_contact_record(contact) for contact in sorted(row.contacts, key=lambda item: item.sort_order))
        if include_profile
        else ()
    )
    kind = row.identifier_type if include_profile and row.identifier_type_id is not None else None
    author = author_of(authors or {}, row.created_by_user_id)
    return SupplierSnapshot(
        id=row.id,
        code=row.code,
        name=row.name,
        is_active=row.is_active,
        identification_number=row.identification_number,
        industry=row.industry,
        contacts=contacts,
        identifier_type_id=row.identifier_type_id if include_profile else None,
        identifier_type_code=None if kind is None else kind.code,
        identifier_type_name=None if kind is None else kind.name,
        identifier_type_name_es=None if kind is None else kind.name_es,
        created_at=row.created_at,
        author_email=None if author is None else author[0],
        author_display_name=None if author is None else author[1],
        receipt_total_formula=ReceiptTotalFormula(
            discount_sign=row.receipt_discount_sign,
            retention_sign=row.receipt_retention_sign,
            iva_sign=row.receipt_iva_sign,
        ),
    )


def _write_contacts(session: Session, row: Supplier, contacts: tuple[SupplierContactRecord, ...]) -> None:
    if _same_contacts(row, contacts):
        return
    had_contacts = bool(row.contacts)
    row.contacts.clear()
    # Drop the previous main contact before inserting another primary row.
    if had_contacts and inspect(row).persistent:
        session.flush()
    for index, contact in enumerate(contacts):
        row.contacts.append(
            SupplierContact(
                tenant_id=row.tenant_id,
                id=uuid.uuid4(),
                supplier_id=row.id,
                name=contact.name,
                phone=contact.phone,
                email=contact.email,
                webpage=contact.webpage,
                is_primary=contact.is_primary,
                sort_order=index,
            )
        )


def _line_qty_received(line: PurchaseOrderLine) -> Decimal:
    total = Decimal("0")
    for receipt in line.receipts:
        total += receipt.quantity
    return total


def _corrected_ledger_txn_ids(
    session: Session,
    *,
    tenant_id: UUID,
    txn_ids: list[UUID],
) -> set[UUID]:
    if not txn_ids:
        return set()
    correction = aliased(InputTransaction)
    rows = session.execute(
        select(correction.corrects_transaction_id).where(
            correction.tenant_id == tenant_id,
            correction.corrects_transaction_id.in_(txn_ids),
            correction.source_count_line_id.is_(None),
        )
    ).scalars()
    return {row for row in rows if row is not None}


def _line_receipt_snapshots(
    line: PurchaseOrderLine,
    *,
    corrected_txn_ids: set[UUID],
) -> tuple[PurchaseOrderLineReceiptSnapshot, ...]:
    return tuple(
        PurchaseOrderLineReceiptSnapshot(
            receipt_id=receipt.id,
            quantity=receipt.quantity,
            qty_uom=receipt.qty_uom,
            received_at=receipt.received_at,
            input_transaction_id=None if receipt.input_transaction is None else receipt.input_transaction.id,
            already_corrected=(
                receipt.input_transaction.id in corrected_txn_ids if receipt.input_transaction is not None else False
            ),
        )
        for receipt in sorted(line.receipts, key=lambda row: row.received_at)
    )


def _line_snapshot(
    line: PurchaseOrderLine,
    *,
    corrected_txn_ids: set[UUID] | None = None,
) -> PurchaseOrderLineSnapshot:
    qty_received = _line_qty_received(line)
    corrected = corrected_txn_ids or set()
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
        receipts=_line_receipt_snapshots(line, corrected_txn_ids=corrected),
    )


def _po_detail(
    po: PurchaseOrder,
    authors: dict[UUID, tuple[str, str]] | None = None,
    *,
    corrected_txn_ids: set[UUID] | None = None,
) -> PurchaseOrderDetail:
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
        lines=tuple(
            _line_snapshot(line, corrected_txn_ids=corrected_txn_ids)
            for line in sorted(po.lines, key=lambda row: row.line_number)
        ),
        supplier_invoice_ref=po.supplier_invoice_ref,
        cancelled_at=po.cancelled_at,
        purchase_request_id=po.purchase_request_id,
        created_at=po.created_at,
        invoice_date=po.invoice_date,
        author_email=None if (author := author_of(authors or {}, po.created_by_user_id)) is None else author[0],
        author_display_name=None if author is None else author[1],
    )


def _po_summary(
    po: PurchaseOrder,
    authors: dict[UUID, tuple[str, str]] | None = None,
    *,
    receipt_filename: str | None = None,
    include_lines: bool = False,
) -> PurchaseOrderSummary:
    line_views = tuple(
        PurchaseOrderLineReceiptView(
            qty_ordered=line.qty_ordered,
            qty_received=_line_qty_received(line),
            cancelled_at=line.cancelled_at,
        )
        for line in po.lines
    )
    line_snaps = (
        tuple(_line_snapshot(line) for line in sorted(po.lines, key=lambda row: row.line_number))
        if include_lines
        else None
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
        created_at=po.created_at,
        invoice_date=po.invoice_date,
        author_email=None if (author := author_of(authors or {}, po.created_by_user_id)) is None else author[0],
        author_display_name=None if author is None else author[1],
        receipt_filename=receipt_filename,
        line_count=len(po.lines),
        lines=line_snaps,
    )


class SqlAlchemyProcurementRepository:
    """Tenant-scoped supplier and purchase-order reads/writes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _po_detail_with_author(self, tenant_id: UUID, po: PurchaseOrder) -> PurchaseOrderDetail:
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[po.created_by_user_id])
        txn_ids = [
            receipt.input_transaction.id
            for line in po.lines
            for receipt in line.receipts
            if receipt.input_transaction is not None
        ]
        corrected = _corrected_ledger_txn_ids(self._session, tenant_id=tenant_id, txn_ids=txn_ids)
        return _po_detail(po, authors, corrected_txn_ids=corrected)

    def list_suppliers(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_profile: bool = False,
    ) -> PageResult[SupplierSnapshot]:
        """function list_suppliers."""
        limit = page.clamped_limit()
        statement = select(Supplier).where(Supplier.tenant_id == tenant_id)
        if include_profile:
            statement = statement.options(
                selectinload(Supplier.contacts),
                selectinload(Supplier.identifier_type),
            )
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
        authors = load_authors(
            self._session,
            tenant_id=tenant_id,
            user_ids=[row.created_by_user_id for row in page_rows],
        )
        items = tuple(_supplier_snapshot(row, include_profile=include_profile, authors=authors) for row in page_rows)
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor({"code": last.code, "id": str(last.id)})
        return PageResult(items=items, next_cursor=next_cursor)

    def list_supplier_industries(self, *, tenant_id: UUID) -> tuple[str, ...]:
        """Distinct industries already stored on this tenant's suppliers."""
        lowered = func.lower(Supplier.industry)
        rows = self._session.execute(
            select(Supplier.industry)
            .where(Supplier.tenant_id == tenant_id, Supplier.industry.is_not(None))
            .distinct(lowered)
            .order_by(lowered, Supplier.industry.asc())
        ).scalars()
        return tuple(row for row in rows if row)

    def list_supplier_identifier_types(self, *, tenant_id: UUID) -> tuple[SupplierIdentifierTypeRecord, ...]:
        """Every identification type in the tenant, active and inactive."""
        rows = self._session.execute(
            select(SupplierIdentifierType)
            .where(SupplierIdentifierType.tenant_id == tenant_id)
            .order_by(SupplierIdentifierType.code.asc())
        ).scalars()
        return tuple(_identifier_type_record(row) for row in rows)

    def create_supplier_identifier_type(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        data_type: str,
        name_es: str | None = None,
    ) -> SupplierIdentifierTypeRecord:
        """function create_supplier_identifier_type."""
        row = SupplierIdentifierType(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=code,
            name=name,
            name_es=name_es,
            data_type=data_type,
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateSupplierIdentifierTypeError(details={"code": code}) from exc
        return _identifier_type_record(row)

    def update_supplier_identifier_type(
        self,
        *,
        tenant_id: UUID,
        type_id: UUID,
        is_active: bool | None = None,
        name: str | None = None,
        name_es: str | None = None,
        set_name_es: bool = False,
    ) -> SupplierIdentifierTypeRecord:
        """Patch active flag and/or display labels."""
        row = self._session.get(SupplierIdentifierType, (tenant_id, type_id))
        if row is None:
            raise UnknownSupplierIdentifierTypeError()
        if is_active is not None:
            row.is_active = is_active
        if name is not None:
            row.name = name
        if set_name_es:
            row.name_es = name_es
        self._session.flush()
        return _identifier_type_record(row)

    def _assign_identifier_type(
        self,
        tenant_id: UUID,
        type_id: UUID | None,
        *,
        current_id: UUID | None,
    ) -> SupplierIdentifierType | None:
        if type_id is None:
            return None
        found = self._session.get(SupplierIdentifierType, (tenant_id, type_id))
        if found is None:
            raise UnknownSupplierIdentifierTypeError()
        if not found.is_active and found.id != current_id:
            raise InactiveSupplierIdentifierTypeError()
        return found

    def _require_number_format(self, row: Supplier) -> None:
        number = row.identification_number
        if not number or row.identifier_type_id is None:
            return
        kind = row.identifier_type
        if kind is None:
            return
        assert_identification_number(number, kind.data_type)

    def create_supplier(
        self,
        *,
        tenant_id: UUID,
        request: CreateSupplierRequest,
    ) -> SupplierSnapshot:
        """function create_supplier."""
        kind = self._assign_identifier_type(
            tenant_id,
            request.identifier_type_id,
            current_id=None,
        )
        row = Supplier(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=request.code.strip(),
            name=request.name.strip(),
            identification_number=request.identification_number,
            industry=request.industry,
            identifier_type_id=None if kind is None else kind.id,
            is_active=True,
            created_by_user_id=request.created_by_user_id,
            receipt_discount_sign=request.receipt_total_formula.discount_sign,
            receipt_retention_sign=request.receipt_total_formula.retention_sign,
            receipt_iva_sign=request.receipt_total_formula.iva_sign,
        )
        row.identifier_type = kind
        self._require_number_format(row)
        _write_contacts(self._session, row, request.contacts)
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            if _duplicate_supplier_code(exc):
                raise DuplicateSupplierCodeError(details={"code": request.code}) from exc
            raise
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[row.created_by_user_id])
        return _supplier_snapshot(row, include_profile=True, authors=authors)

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
        if request.set_identification_number:
            row.identification_number = request.identification_number
        if request.set_industry:
            row.industry = request.industry
        if request.set_identifier_type:
            kind = self._assign_identifier_type(
                tenant_id,
                request.identifier_type_id,
                current_id=row.identifier_type_id,
            )
            row.identifier_type = kind
            row.identifier_type_id = None if kind is None else kind.id
        if request.set_identification_number or request.set_identifier_type:
            self._require_number_format(row)
        if request.contacts is not None:
            _write_contacts(self._session, row, request.contacts)
        if request.is_active is not None:
            row.is_active = request.is_active
            if request.is_active:
                row.deleted_at = None
            elif row.deleted_at is None:
                row.deleted_at = datetime.now(tz=UTC)
        if request.receipt_total_formula is not None:
            row.receipt_discount_sign = request.receipt_total_formula.discount_sign
            row.receipt_retention_sign = request.receipt_total_formula.retention_sign
            row.receipt_iva_sign = request.receipt_total_formula.iva_sign
        self._session.flush()
        authors = load_authors(self._session, tenant_id=tenant_id, user_ids=[row.created_by_user_id])
        return _supplier_snapshot(row, include_profile=True, authors=authors)

    def get_supplier_receipt_total_formula(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
    ) -> ReceiptTotalFormula:
        """Return the supplier's configured receipt total formula, or the default when missing."""
        row = self._session.execute(
            select(
                Supplier.receipt_discount_sign,
                Supplier.receipt_retention_sign,
                Supplier.receipt_iva_sign,
            ).where(
                Supplier.tenant_id == tenant_id,
                Supplier.id == supplier_id,
            )
        ).first()
        if row is None:
            return DEFAULT_TOTAL_FORMULA
        return ReceiptTotalFormula(
            discount_sign=row.receipt_discount_sign,
            retention_sign=row.receipt_retention_sign,
            iva_sign=row.receipt_iva_sign,
        )

    def delete_supplier(self, *, tenant_id: UUID, supplier_id: UUID) -> None:
        """Hard-delete a supplier that has no items, orders, or receipt imports."""
        row = self._session.execute(
            select(Supplier).where(
                Supplier.tenant_id == tenant_id,
                Supplier.id == supplier_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise SupplierNotFoundError()
        blockers: list[str] = []
        if self._session.scalar(
            select(InventoryItem.id)
            .where(InventoryItem.tenant_id == tenant_id, InventoryItem.supplier_id == supplier_id)
            .limit(1)
        ):
            blockers.append("inventory_items")
        if self._session.scalar(
            select(PurchaseOrder.id)
            .where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.supplier_id == supplier_id)
            .limit(1)
        ):
            blockers.append("purchase_orders")
        if self._session.scalar(
            select(ReceiptImport.id)
            .where(ReceiptImport.tenant_id == tenant_id, ReceiptImport.supplier_id == supplier_id)
            .limit(1)
        ):
            blockers.append("receipt_imports")
        if blockers:
            raise SupplierInUseError(
                "Cannot delete this supplier while catalog items, orders, or receipts still use it",
                details={"blockers": blockers},
            )
        self._session.execute(
            delete(SupplierContact).where(
                SupplierContact.tenant_id == tenant_id,
                SupplierContact.supplier_id == supplier_id,
            )
        )
        self._session.execute(
            delete(EntityCustomCode).where(
                EntityCustomCode.tenant_id == tenant_id,
                EntityCustomCode.entity_type == "supplier",
                EntityCustomCode.entity_id == supplier_id,
            )
        )
        self._session.delete(row)
        self._session.flush()

    def _receipt_filenames(self, tenant_id: UUID, po_numbers: list[str]) -> dict[str, str]:
        """File name of the intake PDF whose SHA-256 is the order number."""
        hashes = [number for number in po_numbers if len(number) == 64 and all(c in "0123456789abcdef" for c in number)]
        if not hashes:
            return {}
        found = self._session.execute(
            select(ReceiptDocumentBundle.sha256, ReceiptDocumentBundle.original_filename).where(
                ReceiptDocumentBundle.tenant_id == tenant_id,
                ReceiptDocumentBundle.sha256.in_(hashes),
            )
        ).all()
        return {sha256: filename for sha256, filename in found}

    def list_purchase_orders(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        include_lines: bool = False,
        site_ids: Collection[UUID] | None = None,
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
        if site_ids is not None:
            allowed_sites = tuple(dict.fromkeys(site_ids))
            if not allowed_sites:
                return PageResult(items=(), next_cursor=None)
            statement = statement.where(PurchaseOrder.destination_site_id.in_(allowed_sites))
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
        authors = load_authors(
            self._session,
            tenant_id=tenant_id,
            user_ids=[row.created_by_user_id for row in page_rows],
        )
        filenames = self._receipt_filenames(tenant_id, [row.po_number for row in page_rows])
        items = tuple(
            _po_summary(
                row,
                authors,
                receipt_filename=filenames.get(row.po_number),
                include_lines=include_lines,
            )
            for row in page_rows
        )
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
        return self._po_detail_with_author(tenant_id, po)

    def get_purchase_order_line_anchor(
        self,
        *,
        tenant_id: UUID,
        purchase_order_line_id: UUID,
    ) -> PurchaseOrderLineAnchor:
        row = self._session.execute(
            select(PurchaseOrderLine.id, PurchaseOrderLine.purchase_order_id).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.id == purchase_order_line_id,
            )
        ).one_or_none()
        if row is None:
            raise PurchaseOrderLineNotFoundError()
        return PurchaseOrderLineAnchor(line_id=row[0], purchase_order_id=row[1])

    def find_purchase_order_by_number(
        self,
        *,
        tenant_id: UUID,
        po_number: str,
    ) -> PurchaseOrderDetail | None:
        """Return the order whose number is ``po_number``, if the tenant has one."""
        po = self._session.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.po_number == po_number,
            )
        )
        if po is None:
            return None
        return self._po_detail_with_author(tenant_id, po)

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
            invoice_date=request.invoice_date,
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
        return self._po_detail_with_author(tenant_id, loaded)

    def update_draft_purchase_order(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        supplier_invoice_ref: str | None,
        invoice_date: date | None,
        destination_site_id: UUID | None = None,
        fields: frozenset[str] = frozenset(),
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
        if "supplier_invoice_ref" in fields:
            po.supplier_invoice_ref = (supplier_invoice_ref or "").strip() or None
        if "invoice_date" in fields:
            po.invoice_date = invoice_date
        if "destination_site_id" in fields and destination_site_id is not None:
            po.destination_site_id = destination_site_id
        self._session.flush()
        loaded = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        assert loaded is not None
        return self._po_detail_with_author(tenant_id, loaded)

    def record_invoice_date(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        invoice_date: date,
    ) -> None:
        """Fill the invoice date once. A date already stored, or a confirmed order, stays as it is."""
        po = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        if po is None or po.invoice_date is not None or po.confirmed_at is not None:
            return
        po.invoice_date = invoice_date
        self._session.flush()

    def append_draft_lines(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        lines: tuple[PurchaseOrderLineInput, ...],
    ) -> None:
        """Add priced lines that are not already on an unconfirmed order."""
        po = self._load_po(tenant_id=tenant_id, purchase_order_id=purchase_order_id)
        if po is None or po.confirmed_at is not None or po.cancelled_at is not None or not lines:
            return
        present = {line.item_id for line in po.lines if line.cancelled_at is None}
        next_number = max((line.line_number for line in po.lines), default=0) + 1
        added = False
        for line in lines:
            if line.item_id in present:
                continue
            self._session.add(
                PurchaseOrderLine(
                    tenant_id=tenant_id,
                    id=uuid.uuid4(),
                    purchase_order_id=purchase_order_id,
                    line_number=next_number,
                    item_id=line.item_id,
                    qty_ordered=line.qty_ordered,
                    qty_uom=line.qty_uom.strip(),
                    unit_cost=line.unit_cost,
                    currency=line.currency.strip().upper(),
                    cancelled_at=None,
                )
            )
            present.add(line.item_id)
            next_number += 1
            added = True
        if added:
            self._session.flush()
            self._session.expire(po, ["lines"])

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
        return self._po_detail_with_author(tenant_id, po)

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
        return self._po_detail_with_author(tenant_id, po)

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
        return self._po_detail_with_author(tenant_id, po)

    def _load_po(self, *, tenant_id: UUID, purchase_order_id: UUID) -> PurchaseOrder | None:
        return self._session.execute(
            select(PurchaseOrder)
            .where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.id == purchase_order_id,
            )
            .options(
                selectinload(PurchaseOrder.lines)
                .selectinload(PurchaseOrderLine.receipts)
                .selectinload(PurchaseOrderLineReceipt.input_transaction),
            )
        ).scalar_one_or_none()
