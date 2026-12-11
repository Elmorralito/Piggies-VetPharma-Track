"""SQLAlchemy receipt-import repository and Postgres PDF store.

Default ``DocumentStore`` keeps PDF bytes in ``receipt_document_bundle.content``.
``storage_key`` is server-generated (``ri/{tenant_id}/{bundle_id}``). When
``DOCUMENT_STORE_BACKEND=s3``, use ``S3BackedReceiptDocumentStore`` instead —
Postgres keeps metadata only.
"""

# pylint: disable=too-many-lines

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload, undefer

from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    CompletedExtraction,
    DocumentMetadata,
    EligibleReceiptBin,
    ExtractionSummary,
    InvoiceSegmentWrite,
    LeasedExtractionRun,
    LeaseResult,
    LineFragmentWrite,
    OrgReferenceProductCandidateRow,
    PageArtifactWrite,
    PendingProductProposalSnapshot,
    PendingProductProposalWrite,
    ReceiptImportSnapshot,
    StoredDocument,
    SupplierCatalogCandidateRow,
    TableSegmentWrite,
    TotalComponentWrite,
)
from piggies_vetpharma_track.domain.feed_mill import (
    BIN_STORAGE_GENERAL,
    assert_bin_kind_allowed_for_mode,
    is_bin_kind_allowed_for_mode,
    resolve_effective_storage_mode,
)
from piggies_vetpharma_track.domain.procurement.errors import SupplierNotFoundError
from piggies_vetpharma_track.domain.receipt_intelligence.assembly import (
    BLOCKING_CODES,
    INVOICE_NUMBER_MISSING,
    refresh_assembly_gates,
)
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    DuplicateReceiptDocumentError,
    ReceiptDestinationMismatchError,
    ReceiptImportNotFoundError,
    ReceiptImportStateConflictError,
)
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_APPROVED_FOR_APPLY,
    STATE_CANCELLED,
    STATE_CANCELLED_BY_APPROVER,
    STATE_EXTRACTING,
    STATE_FAILED,
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
    STATE_UPLOADED,
    assert_transition,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    InventoryItem,
    ReferenceProduct,
)
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptAiAssistFeedback,
    ReceiptDocumentBundle,
    ReceiptExtractionRun,
    ReceiptImport,
    ReceiptImportLineFragment,
    ReceiptInvoiceSegment,
    ReceiptPageArtifact,
    ReceiptPendingProduct,
    ReceiptTableSegment,
    ReceiptTotalComponent,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox
from piggies_vetpharma_track.infrastructure.persistence.repositories.procurement import (
    _line_qty_received,
)


def _duplicate_details(
    session: Session,
    *,
    tenant_id: UUID,
    bundle_id: UUID,
    sha256: str,
) -> dict[str, str]:
    """Identify the first import that already owns this checksum."""
    import_id = session.scalar(
        select(ReceiptImport.id)
        .where(
            ReceiptImport.tenant_id == tenant_id,
            ReceiptImport.source_bundle_id == bundle_id,
        )
        .order_by(ReceiptImport.created_at)
        .limit(1)
    )
    details = {"sha256": sha256, "bundle_id": str(bundle_id)}
    if import_id is not None:
        details["receipt_import_id"] = str(import_id)
    return details


def _stored(row: ReceiptDocumentBundle) -> StoredDocument:
    return StoredDocument(
        bundle_id=row.id,
        storage_key=row.storage_key,
        sha256=row.sha256,
        mime_type=row.mime_type,
        byte_size=row.byte_size,
        page_count=row.page_count,
        original_filename=row.original_filename,
    )


def _summary(
    run: ReceiptExtractionRun,
    *,
    pages: tuple[PageArtifactWrite, ...] = (),
    invoices: tuple[InvoiceSegmentWrite, ...] = (),
    tables: tuple[TableSegmentWrite, ...] = (),
    lines: tuple[LineFragmentWrite, ...] = (),
    totals: tuple[TotalComponentWrite, ...] = (),
) -> ExtractionSummary:
    codes = tuple(str(code) for code in (run.blocking_codes or []))
    numbers = tuple(str(number) for number in (run.invoice_numbers or []))
    return ExtractionSummary(
        run_id=run.id,
        status=run.status,
        input_method=run.input_method,
        blocking_codes=codes,
        submission_blocked=bool(run.submission_blocked),
        invoice_numbers=numbers,
        page_artifact_count=len(pages),
        pages=pages,
        invoices=invoices,
        tables=tables,
        lines=lines,
        totals=totals,
        ai_assist=dict(run.ai_assist) if run.ai_assist else None,
    )


@dataclass(frozen=True, slots=True)
class _LinkedOrder:
    """PO dates keyed by receipt PDF hash (``po_number``)."""

    status: str
    invoice_date: date | None
    confirmed_at: datetime | None
    cancelled_at: datetime | None


def _snapshot(
    row: ReceiptImport,
    document: ReceiptDocumentBundle | None,
    extraction: ExtractionSummary | None = None,
    *,
    linked: _LinkedOrder | None = None,
) -> ReceiptImportSnapshot:
    return ReceiptImportSnapshot(
        id=row.id,
        supplier_id=row.supplier_id,
        destination_site_id=row.destination_site_id,
        destination_barn_id=row.destination_barn_id,
        state=row.state,
        created_by_user_id=row.created_by_user_id,
        uploaded_at=row.created_at,
        document=None if document is None else _stored(document),
        extraction=extraction,
        line_names=dict(row.line_names or {}),
        receipt_date=None if linked is None else linked.invoice_date,
        approved_at=None if linked is None else linked.confirmed_at,
        cancelled_at=None if linked is None else linked.cancelled_at,
        intake_context=row.intake_context,
        destination_bin_id=row.destination_bin_id,
    )


class SqlAlchemyReceiptDocumentStore:
    """``DocumentStore`` adapter backed by ``receipt_document_bundle``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def put_pdf(self, *, tenant_id: UUID, content: bytes, metadata: DocumentMetadata) -> StoredDocument:
        """Insert one bundle. A repeated checksum raises ``DuplicateReceiptDocumentError``."""
        existing = self._session.scalar(
            select(ReceiptDocumentBundle.id).where(
                ReceiptDocumentBundle.tenant_id == tenant_id,
                ReceiptDocumentBundle.sha256 == metadata.sha256,
            )
        )
        if existing is not None:
            raise DuplicateReceiptDocumentError(
                details=_duplicate_details(
                    self._session,
                    tenant_id=tenant_id,
                    bundle_id=existing,
                    sha256=metadata.sha256,
                )
            )
        bundle_id = uuid4()
        row = ReceiptDocumentBundle(
            tenant_id=tenant_id,
            id=bundle_id,
            storage_key=f"ri/{tenant_id}/{bundle_id}",
            sha256=metadata.sha256,
            mime_type=metadata.mime_type,
            byte_size=metadata.byte_size,
            page_count=metadata.page_count,
            original_filename=metadata.original_filename,
            content=content,
            uploaded_by_user_id=metadata.uploaded_by_user_id,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateReceiptDocumentError(details={"sha256": metadata.sha256}) from exc
        return _stored(row)

    def open(self, *, tenant_id: UUID, storage_key: str) -> bytes:
        """Return original PDF bytes for a server-generated key."""
        if not storage_key.startswith(f"ri/{tenant_id}/"):
            raise ReceiptImportNotFoundError("Receipt document not found")
        row = self._session.scalar(
            select(ReceiptDocumentBundle)
            .where(
                ReceiptDocumentBundle.tenant_id == tenant_id,
                ReceiptDocumentBundle.storage_key == storage_key,
            )
            .options(undefer(ReceiptDocumentBundle.content))
        )
        if row is None or row.content is None:
            raise ReceiptImportNotFoundError("Receipt document not found")
        return bytes(row.content)

    def delete_pdf(self, *, tenant_id: UUID, storage_key: str) -> None:
        """No-op: SQL-backed payloads are removed with the ``receipt_document_bundle`` row."""
        _ = (tenant_id, storage_key)


class SqlAlchemyReceiptImportRepository:  # pylint: disable=too-many-public-methods
    """``ReceiptImportRepository`` adapter."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def require_active_destination(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        destination_bin_id: UUID | None = None,
        intake_context: str = "general",
    ) -> None:
        """Supplier must exist and be active; barn and optional bin must be valid for the site."""
        supplier = self._session.scalar(
            select(Supplier.id).where(
                Supplier.tenant_id == tenant_id,
                Supplier.id == supplier_id,
                Supplier.is_active.is_(True),
                Supplier.deleted_at.is_(None),
            )
        )
        if supplier is None:
            present = self._session.scalar(
                select(Supplier.id).where(Supplier.tenant_id == tenant_id, Supplier.id == supplier_id)
            )
            if present is None:
                raise SupplierNotFoundError()
            raise ReceiptDestinationMismatchError(
                "Supplier is not active",
                details={"supplier_id": str(supplier_id)},
            )
        site_row = self._session.scalar(
            select(Site).where(
                Site.tenant_id == tenant_id,
                Site.id == destination_site_id,
                Site.is_active.is_(True),
                Site.deleted_at.is_(None),
            )
        )
        barn_row = self._session.scalar(
            select(Barn).where(
                Barn.tenant_id == tenant_id,
                Barn.id == destination_barn_id,
                Barn.site_id == destination_site_id,
                Barn.is_active.is_(True),
                Barn.deleted_at.is_(None),
            )
        )
        if site_row is None or barn_row is None:
            raise ReceiptDestinationMismatchError(
                details={
                    "destination_site_id": str(destination_site_id),
                    "destination_barn_id": str(destination_barn_id),
                },
            )
        if destination_bin_id is not None:
            bin_row = self._session.scalar(
                select(Bin)
                .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
                .where(
                    Bin.tenant_id == tenant_id,
                    Bin.id == destination_bin_id,
                    Pen.barn_id == destination_barn_id,
                    Bin.is_active.is_(True),
                    Bin.deleted_at.is_(None),
                    Pen.is_active.is_(True),
                    Pen.deleted_at.is_(None),
                )
            )
            if bin_row is None:
                raise ReceiptDestinationMismatchError(
                    "Destination bin is missing, inactive, or outside the selected barn",
                    details={
                        "destination_barn_id": str(destination_barn_id),
                        "destination_bin_id": str(destination_bin_id),
                    },
                )
            if intake_context == "feed_mill" or bin_row.storage_kind != BIN_STORAGE_GENERAL:
                effective_mode, _ = resolve_effective_storage_mode(
                    site_mode=site_row.feed_storage_mode,
                    barn_mode=barn_row.feed_storage_mode,
                )
                assert_bin_kind_allowed_for_mode(
                    storage_kind=bin_row.storage_kind,
                    effective_mode=effective_mode,
                )

    def add(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        created_by_user_id: UUID,
        intake_context: str = "general",
        destination_bin_id: UUID | None = None,
    ) -> ReceiptImportSnapshot:
        """Insert an uploaded import with no bundle."""
        row = ReceiptImport(
            tenant_id=tenant_id,
            id=uuid4(),
            supplier_id=supplier_id,
            destination_site_id=destination_site_id,
            destination_barn_id=destination_barn_id,
            destination_bin_id=destination_bin_id,
            intake_context=intake_context,
            source_bundle_id=None,
            state=STATE_UPLOADED,
            created_by_user_id=created_by_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return _snapshot(row, None)

    def list_recent(self, *, tenant_id: UUID, limit: int) -> tuple[ReceiptImportSnapshot, ...]:
        """Newest imports. Document metadata only; lines load on get."""
        rows = self._session.scalars(
            select(ReceiptImport)
            .where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.source_bundle_id.is_not(None),
            )
            .order_by(ReceiptImport.created_at.desc())
            .limit(limit)
        ).all()
        snapshots: list[ReceiptImportSnapshot] = []
        advanced = False
        orders = self._linked_orders(
            tenant_id=tenant_id,
            po_numbers={document.sha256 for row in rows if (document := self._bundle(tenant_id, row)) is not None},
        )
        for row in rows:
            document = self._bundle(tenant_id, row)
            linked = None if document is None else orders.get(document.sha256)
            if linked is not None:
                advanced = self._follow_order(row, linked.status) or advanced
            snapshots.append(_snapshot(row, document, None, linked=linked))
        if advanced:
            self._session.commit()
        return tuple(snapshots)

    def _bundle(self, tenant_id: UUID, row: ReceiptImport) -> ReceiptDocumentBundle | None:
        if row.source_bundle_id is None:
            return None
        return self._session.get(ReceiptDocumentBundle, (tenant_id, row.source_bundle_id))

    def _linked_orders(self, *, tenant_id: UUID, po_numbers: set[str]) -> dict[str, _LinkedOrder]:
        """Order status and dates per PDF hash (``po_number``)."""
        if not po_numbers:
            return {}
        found = self._session.execute(
            select(
                PurchaseOrder.po_number,
                PurchaseOrder.invoice_date,
                PurchaseOrder.confirmed_at,
                PurchaseOrder.cancelled_at,
            ).where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.po_number.in_(po_numbers),
            )
        ).all()
        return {
            number: _LinkedOrder(
                status=(
                    "cancelled" if cancelled_at is not None else "confirmed" if confirmed_at is not None else "open"
                ),
                invoice_date=invoice_date,
                confirmed_at=confirmed_at,
                cancelled_at=cancelled_at,
            )
            for number, invoice_date, confirmed_at, cancelled_at in found
        }

    def _follow_order(self, row: ReceiptImport, order_status: str) -> bool:
        """Bring an import opened before the order hooks existed in line with its order."""
        if order_status == "confirmed":
            return self._advance_to_approved(row)
        if order_status == "open" and row.state == STATE_NEEDS_REVIEW:
            row.state = STATE_PENDING_APPROVAL
        elif order_status == "cancelled" and row.state in {
            STATE_NEEDS_REVIEW,
            STATE_PENDING_APPROVAL,
            STATE_APPROVED_FOR_APPLY,
        }:
            row.state = STATE_CANCELLED_BY_APPROVER
        else:
            return False
        self._session.flush()
        return True

    def set_line_name(self, *, tenant_id: UUID, receipt_import_id: UUID, key: str, name: str) -> None:
        """Store the reviewed name for one parsed row. The extraction evidence stays as read."""
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        row.line_names = {**(row.line_names or {}), key: name}
        self._session.flush()

    def set_manual_invoice_number(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        invoice_number: str,
    ) -> ReceiptImportSnapshot:
        """Persist a free-text invoice number and drop ``INVOICE_NUMBER_MISSING``."""
        value = invoice_number.strip()
        if not value:
            raise ReceiptImportStateConflictError(details={"reason": "invoice_number_required"})
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        run = self._session.scalar(
            select(ReceiptExtractionRun)
            .where(
                ReceiptExtractionRun.tenant_id == tenant_id,
                ReceiptExtractionRun.receipt_import_id == receipt_import_id,
            )
            .order_by(ReceiptExtractionRun.created_at.desc())
            .limit(1)
        )
        if run is None:
            raise ReceiptImportNotFoundError()
        run.invoice_numbers = [value]
        codes = [str(code) for code in (run.blocking_codes or []) if str(code) != INVOICE_NUMBER_MISSING]
        run.blocking_codes = codes
        run.submission_blocked = any(code in BLOCKING_CODES for code in codes)
        self._session.flush()
        return self.get(tenant_id=tenant_id, receipt_import_id=receipt_import_id)

    def note_order_opened(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        """Move ``needs_review`` to ``pending_approval`` after the draft order is opened."""
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None or row.state != STATE_NEEDS_REVIEW:
            return
        assert_transition(row.state, STATE_PENDING_APPROVAL)
        row.state = STATE_PENDING_APPROVAL
        self._session.flush()

    def note_linked_order_confirmed(self, *, tenant_id: UUID, sha256: str) -> None:
        """Walk needs_review → pending_approval → approved_for_apply for this PDF."""
        import_id = self.find_import_id_by_document_sha256(tenant_id=tenant_id, sha256=sha256)
        if import_id is None:
            return
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == import_id,
            )
        )
        if row is not None:
            self._advance_to_approved(row)

    def note_linked_order_cancelled(self, *, tenant_id: UUID, sha256: str) -> None:
        """Mark the import cancelled by the approver. The PDF stays as evidence."""
        import_id = self.find_import_id_by_document_sha256(tenant_id=tenant_id, sha256=sha256)
        if import_id is None:
            return
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == import_id,
            )
        )
        if row is None or row.state == STATE_CANCELLED_BY_APPROVER:
            return
        assert_transition(row.state, STATE_CANCELLED_BY_APPROVER)
        row.state = STATE_CANCELLED_BY_APPROVER
        self._session.execute(
            update(ReceiptPendingProduct)
            .where(
                ReceiptPendingProduct.tenant_id == tenant_id,
                ReceiptPendingProduct.receipt_import_id == import_id,
                ReceiptPendingProduct.status == "pending",
            )
            .values(status="cancelled", updated_at=datetime.now(UTC))
        )
        self._session.flush()

    def reopen_after_approver_cancel(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
    ) -> ReceiptImportSnapshot:
        """Revive the draft PO and re-queue PDF extraction (not straight to review)."""
        row = self._session.scalar(
            select(ReceiptImport)
            .where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
            .with_for_update()
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        if row.state != STATE_CANCELLED_BY_APPROVER:
            raise ReceiptImportStateConflictError(details={"state": row.state})
        document = self._bundle(tenant_id, row)
        if document is None:
            raise ReceiptImportStateConflictError(
                details={"state": row.state, "has_document": False},
            )
        self._revive_cancelled_order(tenant_id, document.sha256, state=row.state)
        self._session.execute(
            update(ReceiptPendingProduct)
            .where(
                ReceiptPendingProduct.tenant_id == tenant_id,
                ReceiptPendingProduct.receipt_import_id == receipt_import_id,
                ReceiptPendingProduct.status == "cancelled",
            )
            .values(status="pending", updated_at=datetime.now(UTC))
        )
        self.queue_extraction(tenant_id=tenant_id, receipt_import_id=receipt_import_id)
        return self._load(tenant_id=tenant_id, receipt_import_id=receipt_import_id, lock=False)

    def _advance_to_approved(self, row: ReceiptImport) -> bool:
        steps = {
            STATE_NEEDS_REVIEW: STATE_PENDING_APPROVAL,
            STATE_PENDING_APPROVAL: STATE_APPROVED_FOR_APPLY,
        }
        changed = False
        while row.state in steps:
            target = steps[row.state]
            assert_transition(row.state, target)
            row.state = target
            changed = True
        if changed:
            self._session.flush()
        return changed

    def get(self, *, tenant_id: UUID, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Load one import without locking it."""
        return self._load(tenant_id=tenant_id, receipt_import_id=receipt_import_id, lock=False)

    def get_for_update(self, *, tenant_id: UUID, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Load one import with ``FOR UPDATE``."""
        return self._load(tenant_id=tenant_id, receipt_import_id=receipt_import_id, lock=True)

    def attach_bundle(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        document: StoredDocument,
    ) -> ReceiptImportSnapshot:
        """Link the locked import to ``document`` and keep state ``uploaded``."""
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        row.source_bundle_id = document.bundle_id
        self._session.flush()
        return self._load(tenant_id=tenant_id, receipt_import_id=receipt_import_id, lock=False)

    def list_active_supplier_items(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
    ) -> tuple[tuple[UUID, str, str, UUID], ...]:
        """Active supplier items used to bind parsed receipt lines."""
        rows = self._session.scalars(
            select(InventoryItem).where(
                InventoryItem.tenant_id == tenant_id,
                InventoryItem.supplier_id == supplier_id,
                InventoryItem.is_active.is_(True),
                InventoryItem.deleted_at.is_(None),
            )
        ).all()
        return tuple((row.id, row.name, row.base_uom, row.reference_product_id) for row in rows)

    def list_supplier_catalog_candidates(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
    ) -> tuple[SupplierCatalogCandidateRow, ...]:
        """Active supplier items with feed sack_weight and bulk_density metadata."""
        rows = self._session.scalars(
            select(InventoryItem)
            .where(
                InventoryItem.tenant_id == tenant_id,
                InventoryItem.supplier_id == supplier_id,
                InventoryItem.is_active.is_(True),
                InventoryItem.deleted_at.is_(None),
            )
            .options(
                selectinload(InventoryItem.feed_ingredient),
                selectinload(InventoryItem.reference_product),
            )
        ).all()
        return tuple(
            SupplierCatalogCandidateRow(
                item_id=row.id,
                name=row.name,
                base_uom=row.base_uom,
                reference_product_id=row.reference_product_id,
                item_class=row.item_class,
                sack_weight=row.feed_ingredient.sack_weight if row.feed_ingredient is not None else None,
                bulk_density=row.reference_product.bulk_density if row.reference_product is not None else None,
                supplier_sku=row.supplier_sku,
                iva_percent=row.iva_percent,
            )
            for row in rows
        )

    def list_org_reference_product_candidates(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[OrgReferenceProductCandidateRow, ...]:
        """Active reference products for AI assist when a supplier SKU is not yet registered."""
        rows = self._session.scalars(
            select(ReferenceProduct)
            .where(
                ReferenceProduct.tenant_id == tenant_id,
                ReferenceProduct.is_active.is_(True),
            )
            .order_by(ReferenceProduct.name, ReferenceProduct.id)
        ).all()
        return tuple(
            OrgReferenceProductCandidateRow(
                reference_product_id=row.id,
                name=row.name,
                base_uom=row.base_uom,
                item_class=row.item_class,
            )
            for row in rows
        )

    def list_eligible_bins(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        barn_id: UUID | None = None,
        intake_context: str = "general",
    ) -> tuple[EligibleReceiptBin, ...]:
        """List active user-visible bins under a site/barn allowed by effective feed storage mode."""
        stmt = (
            select(Bin, Pen, Barn, Site)
            .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
            .join(Barn, (Barn.tenant_id == Pen.tenant_id) & (Barn.id == Pen.barn_id))
            .join(Site, (Site.tenant_id == Barn.tenant_id) & (Site.id == Barn.site_id))
            .where(
                Bin.tenant_id == tenant_id,
                Site.id == site_id,
                Bin.code != "_DEFAULT",
                Bin.is_active.is_(True),
                Bin.deleted_at.is_(None),
                Pen.is_active.is_(True),
                Pen.deleted_at.is_(None),
                Barn.is_active.is_(True),
                Barn.deleted_at.is_(None),
                Site.is_active.is_(True),
                Site.deleted_at.is_(None),
            )
            .order_by(Barn.code, Pen.code, Bin.code)
        )
        if intake_context == "feed_mill":
            stmt = stmt.where(Bin.storage_kind.in_(("sack_storage", "hopper")))
        if barn_id is not None:
            stmt = stmt.where(Barn.id == barn_id)
        rows = self._session.execute(stmt).all()
        eligible: list[EligibleReceiptBin] = []
        for bin_row, pen_row, barn_row, site_row in rows:
            effective_mode, _ = resolve_effective_storage_mode(
                site_mode=site_row.feed_storage_mode,
                barn_mode=barn_row.feed_storage_mode,
            )
            if not is_bin_kind_allowed_for_mode(
                storage_kind=bin_row.storage_kind,
                effective_mode=effective_mode,
            ):
                continue
            eligible.append(
                EligibleReceiptBin(
                    bin_id=bin_row.id,
                    bin_code=bin_row.code,
                    bin_name=bin_row.name,
                    pen_id=pen_row.id,
                    barn_id=barn_row.id,
                    barn_name=barn_row.name,
                    storage_kind=bin_row.storage_kind,
                    effective_feed_storage_mode=effective_mode,
                    capacity_quantity=bin_row.capacity_quantity,
                    capacity_uom=bin_row.capacity_uom,
                )
            )
        return tuple(eligible)

    def find_import_id_by_document_sha256(
        self,
        *,
        tenant_id: UUID,
        sha256: str,
    ) -> UUID | None:
        """Newest import whose PDF hash matches ``sha256``."""
        return self._session.scalar(
            select(ReceiptImport.id)
            .join(
                ReceiptDocumentBundle,
                and_(
                    ReceiptDocumentBundle.tenant_id == ReceiptImport.tenant_id,
                    ReceiptDocumentBundle.id == ReceiptImport.source_bundle_id,
                ),
            )
            .where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptDocumentBundle.sha256 == sha256,
            )
            .order_by(ReceiptImport.created_at.desc())
            .limit(1)
        )

    def cancel(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        cancelled_by_user_id: UUID | None = None,
    ) -> None:
        """Remove an import the state machine allows to cancel, with its PDF and extraction rows.

        An unconfirmed order for this PDF is cancelled in the same step, and its lines with it.
        A confirmed order, or one already cancelled, keeps the receipt. The outbox records who cancelled.
        """
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        if row.state != STATE_CANCELLED:
            assert_transition(row.state, STATE_CANCELLED)
        bundle = self._bundle(tenant_id, row)
        if bundle is not None:
            self._release_unconfirmed_order(tenant_id, bundle.sha256, state=row.state)
        emit_outbox(
            self._session,
            tenant_id=tenant_id,
            event_type="receipt_import.cancelled",
            aggregate_type="receipt_import",
            aggregate_id=row.id,
            payload={
                "state": STATE_CANCELLED,
                "prior_state": row.state,
                "cancelled_by_user_id": None if cancelled_by_user_id is None else str(cancelled_by_user_id),
                "created_by_user_id": str(row.created_by_user_id),
                "original_filename": None if bundle is None else bundle.original_filename,
                "sha256": None if bundle is None else bundle.sha256,
            },
        )
        self._purge_import(tenant_id, row)

    def set_supplier(self, *, tenant_id: UUID, receipt_import_id: UUID, supplier_id: UUID) -> ReceiptImportSnapshot:
        """Move a reviewed receipt and its unconfirmed order onto another active supplier."""
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        if row.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            raise ReceiptImportStateConflictError(
                "The supplier can be changed while the receipt is in review or pending approval",
                details={"state": row.state},
            )
        self.require_active_destination(
            tenant_id=tenant_id,
            supplier_id=supplier_id,
            destination_site_id=row.destination_site_id,
            destination_barn_id=row.destination_barn_id,
        )
        if row.supplier_id != supplier_id:
            bundle = self._bundle(tenant_id, row)
            if bundle is not None:
                self._move_unconfirmed_order(tenant_id, bundle.sha256, supplier_id, state=row.state)
            row.supplier_id = supplier_id
            self._session.flush()
        return self._load(tenant_id=tenant_id, receipt_import_id=receipt_import_id, lock=False)

    def resolve_barn_for_site(
        self,
        *,
        tenant_id: UUID,
        destination_site_id: UUID,
        preferred_barn_id: UUID | None = None,
    ) -> UUID:
        """Prefer ``preferred_barn_id`` when it belongs to the site; otherwise the first active barn."""
        if preferred_barn_id is not None:
            kept = self._session.scalar(
                select(Barn.id).where(
                    Barn.tenant_id == tenant_id,
                    Barn.id == preferred_barn_id,
                    Barn.site_id == destination_site_id,
                    Barn.is_active.is_(True),
                    Barn.deleted_at.is_(None),
                )
            )
            if kept is not None:
                return kept
        barn_id = self._session.scalar(
            select(Barn.id)
            .where(
                Barn.tenant_id == tenant_id,
                Barn.site_id == destination_site_id,
                Barn.is_active.is_(True),
                Barn.deleted_at.is_(None),
            )
            .order_by(Barn.created_at.asc())
            .limit(1)
        )
        if barn_id is None:
            raise ReceiptDestinationMismatchError(
                "No active barn on the destination site",
                details={"destination_site_id": str(destination_site_id)},
            )
        return barn_id

    def set_destination(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        destination_bin_id: UUID | None = None,
    ) -> ReceiptImportSnapshot:
        """Move a reviewed receipt and its unconfirmed order onto another active site/barn/bin."""
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        if row.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
            raise ReceiptImportStateConflictError(
                "The site can be changed while the receipt is in review or pending approval",
                details={"state": row.state},
            )
        self.require_active_destination(
            tenant_id=tenant_id,
            supplier_id=row.supplier_id,
            destination_site_id=destination_site_id,
            destination_barn_id=destination_barn_id,
            destination_bin_id=destination_bin_id,
            intake_context=row.intake_context,
        )
        if (
            row.destination_site_id == destination_site_id
            and row.destination_barn_id == destination_barn_id
            and row.destination_bin_id == destination_bin_id
        ):
            return self._load(tenant_id=tenant_id, receipt_import_id=receipt_import_id, lock=False)
        bundle = self._bundle(tenant_id, row)
        if bundle is not None:
            self._move_unconfirmed_order_destination(
                tenant_id,
                bundle.sha256,
                destination_site_id,
                state=row.state,
            )
        row.destination_site_id = destination_site_id
        row.destination_barn_id = destination_barn_id
        row.destination_bin_id = destination_bin_id
        self._session.flush()
        return self._load(tenant_id=tenant_id, receipt_import_id=receipt_import_id, lock=False)

    def _order_for_sha(self, tenant_id: UUID, sha256: str) -> PurchaseOrder | None:
        return self._session.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.po_number == sha256,
            )
        )

    def _release_unconfirmed_order(self, tenant_id: UUID, sha256: str, *, state: str) -> None:
        """Cancel the draft order opened from this PDF. A confirmed order stops the removal."""
        po = self._order_for_sha(tenant_id, sha256)
        if po is None:
            return
        if po.confirmed_at is not None or po.cancelled_at is not None:
            raise ReceiptImportStateConflictError(
                "Receipt import already has a purchase order",
                details={"state": state, "purchase_order_id": str(po.id)},
            )
        self._cancel_draft_lines(tenant_id, po)

    def _move_unconfirmed_order(self, tenant_id: UUID, sha256: str, supplier_id: UUID, *, state: str) -> None:
        """Retarget the draft order. Its current lines stay with the previous supplier, so they close."""
        po = self._order_for_sha(tenant_id, sha256)
        if po is None:
            return
        if po.confirmed_at is not None or po.cancelled_at is not None:
            raise ReceiptImportStateConflictError(
                "The purchase order is already approved",
                details={"state": state, "purchase_order_id": str(po.id)},
            )
        po.supplier_id = supplier_id
        now = datetime.now(UTC)
        for line in self._session.scalars(
            select(PurchaseOrderLine).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id == po.id,
                PurchaseOrderLine.cancelled_at.is_(None),
            )
        ):
            line.cancelled_at = now
        self._session.flush()

    def _move_unconfirmed_order_destination(
        self,
        tenant_id: UUID,
        sha256: str,
        destination_site_id: UUID,
        *,
        state: str,
    ) -> None:
        """Retarget the draft order's site. Lines stay: they are not site-scoped catalog rows."""
        po = self._order_for_sha(tenant_id, sha256)
        if po is None:
            return
        if po.confirmed_at is not None or po.cancelled_at is not None:
            raise ReceiptImportStateConflictError(
                "The purchase order is already approved",
                details={"state": state, "purchase_order_id": str(po.id)},
            )
        po.destination_site_id = destination_site_id
        self._session.flush()

    def _cancel_draft_lines(self, tenant_id: UUID, po: PurchaseOrder) -> None:
        now = datetime.now(UTC)
        po.cancelled_at = now
        for line in self._session.scalars(
            select(PurchaseOrderLine).where(
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.purchase_order_id == po.id,
                PurchaseOrderLine.cancelled_at.is_(None),
            )
        ):
            line.cancelled_at = now
        self._session.flush()

    def _revive_cancelled_order(self, tenant_id: UUID, sha256: str, *, state: str) -> None:
        """Clear cancel (and confirmation) on the PDF-backed PO so it is an open draft again."""
        po = self._session.scalar(
            select(PurchaseOrder)
            .where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.po_number == sha256,
            )
            .options(selectinload(PurchaseOrder.lines))
        )
        if po is None or po.cancelled_at is None:
            return
        if any(_line_qty_received(line) > 0 for line in po.lines):
            raise ReceiptImportStateConflictError(
                "Receipt order has received quantity and cannot be reopened",
                details={"state": state, "purchase_order_id": str(po.id)},
            )
        for line in po.lines:
            if line.cancelled_at is not None:
                line.cancelled_at = None
        po.cancelled_at = None
        po.confirmed_at = None
        self._session.flush()

    def _detach_ai_assist_feedback(self, tenant_id: UUID, receipt_import_id: UUID) -> None:
        """Break the live FK so feedback survives; ``source_receipt_import_id`` keeps provenance."""
        self._session.execute(
            update(ReceiptAiAssistFeedback)
            .where(
                ReceiptAiAssistFeedback.tenant_id == tenant_id,
                ReceiptAiAssistFeedback.receipt_import_id == receipt_import_id,
            )
            .values(receipt_import_id=None)
        )
        self._session.flush()

    def _purge_import(self, tenant_id: UUID, row: ReceiptImport) -> None:
        """Delete extraction evidence, the import, and its PDF when nothing else points at the file.

        AI-assist feedback rows are kept for tuning review; only the import link is cleared.
        """
        run_ids = list(
            self._session.scalars(
                select(ReceiptExtractionRun.id).where(
                    ReceiptExtractionRun.tenant_id == tenant_id,
                    ReceiptExtractionRun.receipt_import_id == row.id,
                )
            )
        )
        if run_ids:
            for model in (
                ReceiptImportLineFragment,
                ReceiptInvoiceSegment,
                ReceiptTableSegment,
                ReceiptTotalComponent,
                ReceiptPageArtifact,
            ):
                self._session.execute(
                    delete(model).where(
                        model.tenant_id == tenant_id,
                        model.extraction_run_id.in_(run_ids),
                    )
                )
            self._session.execute(
                delete(ReceiptExtractionRun).where(
                    ReceiptExtractionRun.tenant_id == tenant_id,
                    ReceiptExtractionRun.receipt_import_id == row.id,
                )
            )
        self._detach_ai_assist_feedback(tenant_id, row.id)
        bundle_id = row.source_bundle_id
        self._session.delete(row)
        self._session.flush()
        if bundle_id is None:
            return
        still_used = self._session.scalar(
            select(ReceiptImport.id).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.source_bundle_id == bundle_id,
            )
        )
        if still_used is not None:
            return
        bundle = self._session.get(ReceiptDocumentBundle, (tenant_id, bundle_id))
        if bundle is not None:
            self._session.delete(bundle)
            self._session.flush()

    def queue_extraction(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        """Transition the import to ``extracting`` and insert one pending run."""
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        assert_transition(row.state, STATE_EXTRACTING)
        row.state = STATE_EXTRACTING
        self._session.add(
            ReceiptExtractionRun(
                tenant_id=tenant_id,
                id=uuid4(),
                receipt_import_id=receipt_import_id,
                status="pending",
                blocking_codes=[],
                invoice_numbers=[],
                submission_blocked=False,
            )
        )
        self._session.flush()

    def lease_next(self, *, tenant_id: UUID, receipt_import_id: UUID | None = None) -> LeaseResult:
        """Lock one pending run with ``FOR UPDATE SKIP LOCKED`` and mark it running.

        When ``receipt_import_id`` is set, only that import's pending run is eligible
        (Hatchet event path). Omitting it drains oldest-first (reconciler / poller).
        A pending run whose PDF is missing is marked failed so the queue moves on.
        """
        filters = [
            ReceiptExtractionRun.tenant_id == tenant_id,
            ReceiptExtractionRun.status == "pending",
        ]
        if receipt_import_id is not None:
            filters.append(ReceiptExtractionRun.receipt_import_id == receipt_import_id)
        run = self._session.scalar(
            select(ReceiptExtractionRun)
            .where(*filters)
            .order_by(ReceiptExtractionRun.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if run is None:
            return LeaseResult()
        receipt_import = self._session.get(ReceiptImport, (tenant_id, run.receipt_import_id))
        bundle = None
        if receipt_import is not None and receipt_import.source_bundle_id is not None:
            bundle = self._session.get(ReceiptDocumentBundle, (tenant_id, receipt_import.source_bundle_id))
        if receipt_import is None or bundle is None:
            self._abandon(run, receipt_import)
            return LeaseResult(abandoned=True)
        run.status = "running"
        run.started_at = datetime.now(tz=UTC)
        self._session.flush()
        return LeaseResult(
            run=LeasedExtractionRun(
                run_id=run.id,
                receipt_import_id=receipt_import.id,
                storage_key=bundle.storage_key,
            )
        )

    def _abandon(self, run: ReceiptExtractionRun, receipt_import: ReceiptImport | None) -> None:
        """Fail a run that cannot be read. Does not write inventory rows."""
        if receipt_import is not None and receipt_import.state == STATE_EXTRACTING:
            assert_transition(receipt_import.state, STATE_FAILED)
            receipt_import.state = STATE_FAILED
        run.status = "failed"
        run.finished_at = datetime.now(tz=UTC)
        self._session.flush()

    def complete(self, *, tenant_id: UUID, run_id: UUID, extraction: CompletedExtraction) -> None:
        """Store artifacts and move the import from ``extracting`` to ``needs_review``."""
        run = self._session.get(ReceiptExtractionRun, (tenant_id, run_id))
        if run is None:
            raise ReceiptImportNotFoundError()
        receipt_import = self._session.get(ReceiptImport, (tenant_id, run.receipt_import_id))
        if receipt_import is None:
            raise ReceiptImportNotFoundError()
        assert_transition(receipt_import.state, STATE_NEEDS_REVIEW)
        receipt_import.state = STATE_NEEDS_REVIEW
        run.status = "succeeded"
        run.engine_version = extraction.engine_version
        run.input_method = extraction.input_method
        run.blocking_codes = list(extraction.blocking_codes)
        run.invoice_numbers = list(extraction.invoice_numbers)
        run.submission_blocked = extraction.submission_blocked
        run.ai_assist = dict(extraction.ai_assist) if extraction.ai_assist else None
        run.finished_at = datetime.now(tz=UTC)
        for page in extraction.pages:
            self._session.add(
                ReceiptPageArtifact(
                    tenant_id=tenant_id,
                    id=uuid4(),
                    extraction_run_id=run.id,
                    page_number=page.page_number,
                    input_method=page.input_method,
                    extracted_text=page.extracted_text,
                    tokens=[{"text": text, "x": x, "y": y} for text, x, y in page.tokens],
                )
            )
        for segment in extraction.invoices:
            self._session.add(
                ReceiptInvoiceSegment(
                    tenant_id=tenant_id,
                    id=uuid4(),
                    extraction_run_id=run.id,
                    invoice_number=segment.invoice_number,
                    start_page=segment.start_page,
                    end_page=segment.end_page,
                    status=segment.status,
                )
            )
        for table in extraction.tables:
            self._session.add(
                ReceiptTableSegment(
                    tenant_id=tenant_id,
                    id=uuid4(),
                    extraction_run_id=run.id,
                    start_page=table.start_page,
                    end_page=table.end_page,
                    header_signature=table.header_signature,
                    continuation=table.continuation,
                )
            )
        for line in extraction.lines:
            self._session.add(
                ReceiptImportLineFragment(
                    tenant_id=tenant_id,
                    id=uuid4(),
                    extraction_run_id=run.id,
                    page_number=line.page_number,
                    line_index=line.line_index,
                    raw_text=line.raw_text,
                    continuation=line.continuation,
                )
            )
        for total in extraction.totals:
            self._session.add(
                ReceiptTotalComponent(
                    tenant_id=tenant_id,
                    id=uuid4(),
                    extraction_run_id=run.id,
                    page_number=total.page_number,
                    label=total.label,
                    scope=total.scope,
                    amount_text=total.amount_text,
                )
            )
        self._session.flush()

    def fail(self, *, tenant_id: UUID, run_id: UUID) -> None:
        """Mark the run and import failed. Writes no inventory rows."""
        run = self._session.get(ReceiptExtractionRun, (tenant_id, run_id))
        if run is None or run.status not in {"pending", "running"}:
            return
        receipt_import = self._session.get(ReceiptImport, (tenant_id, run.receipt_import_id))
        if receipt_import is None or receipt_import.state != STATE_EXTRACTING:
            return
        assert_transition(receipt_import.state, STATE_FAILED)
        receipt_import.state = STATE_FAILED
        run.status = "failed"
        run.finished_at = datetime.now(tz=UTC)
        self._session.flush()

    def _load(self, *, tenant_id: UUID, receipt_import_id: UUID, lock: bool) -> ReceiptImportSnapshot:
        stmt = select(ReceiptImport).where(
            ReceiptImport.tenant_id == tenant_id,
            ReceiptImport.id == receipt_import_id,
        )
        if lock:
            stmt = stmt.with_for_update()
        row = self._session.scalar(stmt)
        if row is None:
            raise ReceiptImportNotFoundError()
        document = None
        if row.source_bundle_id is not None:
            document = self._session.get(ReceiptDocumentBundle, (tenant_id, row.source_bundle_id))
        linked = None
        if document is not None:
            linked = self._linked_orders(tenant_id=tenant_id, po_numbers={document.sha256}).get(document.sha256)
        return _snapshot(row, document, self._latest_extraction(tenant_id, row.id), linked=linked)

    def update_ai_assist(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        ai_assist: Mapping[str, object],
    ) -> None:
        """Overwrite ``ai_assist`` on the newest extraction run for this import."""
        run = self._session.scalar(
            select(ReceiptExtractionRun)
            .where(
                ReceiptExtractionRun.tenant_id == tenant_id,
                ReceiptExtractionRun.receipt_import_id == receipt_import_id,
            )
            .order_by(ReceiptExtractionRun.created_at.desc())
            .limit(1)
        )
        if run is None:
            raise ReceiptImportNotFoundError()
        run.ai_assist = dict(ai_assist)
        self._session.flush()

    def _latest_extraction(self, tenant_id: UUID, receipt_import_id: UUID) -> ExtractionSummary | None:
        run = self._session.scalar(
            select(ReceiptExtractionRun)
            .where(
                ReceiptExtractionRun.tenant_id == tenant_id,
                ReceiptExtractionRun.receipt_import_id == receipt_import_id,
            )
            .order_by(ReceiptExtractionRun.created_at.desc())
            .limit(1)
        )
        if run is None:
            return None
        pages = self._pages(tenant_id, run.id)
        invoices = self._maybe_refresh_assembly_gates(tenant_id=tenant_id, run=run, pages=pages)
        return _summary(
            run,
            pages=pages,
            invoices=invoices,
            tables=self._tables(tenant_id, run.id),
            lines=self._line_fragments(tenant_id, run.id),
            totals=self._totals(tenant_id, run.id),
        )

    def _maybe_refresh_assembly_gates(
        self,
        *,
        tenant_id: UUID,
        run: ReceiptExtractionRun,
        pages: tuple[PageArtifactWrite, ...],
    ) -> tuple[InvoiceSegmentWrite, ...]:
        """Persist detector fixes onto stored runs so stale INVOICE_NUMBER_MISSING clears on read."""
        if not pages or run.status != "succeeded":
            return self._invoices(tenant_id, run.id)
        refresh = refresh_assembly_gates(
            pages=tuple((page.page_number, page.extracted_text, page.input_method) for page in pages),
            prior_codes=tuple(str(code) for code in (run.blocking_codes or [])),
            prior_invoice_numbers=tuple(str(number) for number in (run.invoice_numbers or [])),
        )
        if not refresh.changed:
            return self._invoices(tenant_id, run.id)
        run.blocking_codes = list(refresh.blocking_codes)
        run.invoice_numbers = list(refresh.invoice_numbers)
        run.submission_blocked = refresh.submission_blocked
        self._session.execute(
            delete(ReceiptInvoiceSegment).where(
                ReceiptInvoiceSegment.tenant_id == tenant_id,
                ReceiptInvoiceSegment.extraction_run_id == run.id,
            )
        )
        for segment in refresh.invoice_segments:
            self._session.add(
                ReceiptInvoiceSegment(
                    tenant_id=tenant_id,
                    id=uuid4(),
                    extraction_run_id=run.id,
                    invoice_number=segment.invoice_number,
                    start_page=segment.start_page,
                    end_page=segment.end_page,
                    status=segment.status,
                )
            )
        self._session.flush()
        return tuple(
            InvoiceSegmentWrite(
                invoice_number=segment.invoice_number,
                start_page=segment.start_page,
                end_page=segment.end_page,
                status=segment.status,
            )
            for segment in refresh.invoice_segments
        )

    def _pages(self, tenant_id: UUID, run_id: UUID) -> tuple[PageArtifactWrite, ...]:
        rows = self._session.scalars(
            select(ReceiptPageArtifact)
            .where(
                ReceiptPageArtifact.tenant_id == tenant_id,
                ReceiptPageArtifact.extraction_run_id == run_id,
            )
            .order_by(ReceiptPageArtifact.page_number)
        )
        pages: list[PageArtifactWrite] = []
        for row in rows:
            tokens = tuple(
                (str(item["text"]), float(item["x"]), float(item["y"]))
                for item in (row.tokens or [])
                if isinstance(item, dict) and "text" in item
            )
            pages.append(
                PageArtifactWrite(
                    page_number=row.page_number,
                    input_method=row.input_method,
                    extracted_text=row.extracted_text,
                    tokens=tokens,
                )
            )
        return tuple(pages)

    def _invoices(self, tenant_id: UUID, run_id: UUID) -> tuple[InvoiceSegmentWrite, ...]:
        rows = self._session.scalars(
            select(ReceiptInvoiceSegment)
            .where(
                ReceiptInvoiceSegment.tenant_id == tenant_id,
                ReceiptInvoiceSegment.extraction_run_id == run_id,
            )
            .order_by(ReceiptInvoiceSegment.start_page)
        )
        return tuple(
            InvoiceSegmentWrite(
                invoice_number=row.invoice_number,
                start_page=row.start_page,
                end_page=row.end_page,
                status=row.status,
            )
            for row in rows
        )

    def _tables(self, tenant_id: UUID, run_id: UUID) -> tuple[TableSegmentWrite, ...]:
        rows = self._session.scalars(
            select(ReceiptTableSegment)
            .where(
                ReceiptTableSegment.tenant_id == tenant_id,
                ReceiptTableSegment.extraction_run_id == run_id,
            )
            .order_by(ReceiptTableSegment.start_page)
        )
        return tuple(
            TableSegmentWrite(
                start_page=row.start_page,
                end_page=row.end_page,
                header_signature=row.header_signature,
                continuation=row.continuation,
            )
            for row in rows
        )

    def _line_fragments(self, tenant_id: UUID, run_id: UUID) -> tuple[LineFragmentWrite, ...]:
        rows = self._session.scalars(
            select(ReceiptImportLineFragment)
            .where(
                ReceiptImportLineFragment.tenant_id == tenant_id,
                ReceiptImportLineFragment.extraction_run_id == run_id,
            )
            .order_by(ReceiptImportLineFragment.page_number, ReceiptImportLineFragment.line_index)
        )
        return tuple(
            LineFragmentWrite(
                page_number=row.page_number,
                line_index=row.line_index,
                raw_text=row.raw_text,
                continuation=row.continuation,
            )
            for row in rows
        )

    def upsert_pending_product(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        proposal: PendingProductProposalWrite,
    ) -> PendingProductProposalSnapshot:
        """Stage or update one pending new-product proposal for a receipt line."""
        existing = self._session.scalar(
            select(ReceiptPendingProduct).where(
                ReceiptPendingProduct.tenant_id == tenant_id,
                ReceiptPendingProduct.receipt_import_id == receipt_import_id,
                ReceiptPendingProduct.line_index == proposal.line_index,
                ReceiptPendingProduct.status == "pending",
            )
        )
        now = datetime.now(UTC)
        if existing is not None:
            existing.raw_text = proposal.raw_text
            existing.name = proposal.name
            existing.item_class = proposal.item_class
            existing.base_uom = proposal.base_uom
            existing.sack_weight = proposal.sack_weight
            existing.bulk_density = proposal.bulk_density
            existing.requires_vfd = proposal.requires_vfd
            existing.withdrawal_days = proposal.withdrawal_days
            existing.storage_condition = proposal.storage_condition
            existing.active_ingredient = proposal.active_ingredient
            existing.qty_ordered = proposal.qty_ordered
            existing.qty_uom = proposal.qty_uom
            existing.unit_cost = proposal.unit_cost
            existing.currency = proposal.currency
            existing.updated_at = now
            self._session.flush()
            return self._pending_product_snapshot(existing)

        row = ReceiptPendingProduct(
            tenant_id=tenant_id,
            id=uuid4(),
            receipt_import_id=receipt_import_id,
            line_index=proposal.line_index,
            raw_text=proposal.raw_text,
            name=proposal.name,
            item_class=proposal.item_class,
            base_uom=proposal.base_uom,
            sack_weight=proposal.sack_weight,
            bulk_density=proposal.bulk_density,
            requires_vfd=proposal.requires_vfd,
            withdrawal_days=proposal.withdrawal_days,
            storage_condition=proposal.storage_condition,
            active_ingredient=proposal.active_ingredient,
            qty_ordered=proposal.qty_ordered,
            qty_uom=proposal.qty_uom,
            unit_cost=proposal.unit_cost,
            currency=proposal.currency,
            status="pending",
            created_by_user_id=proposal.created_by_user_id,
        )
        self._session.add(row)
        self._session.flush()
        return self._pending_product_snapshot(row)

    def list_pending_products(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        status: str | None = "pending",
    ) -> tuple[PendingProductProposalSnapshot, ...]:
        """List staged new-product proposals for one receipt import."""
        stmt = select(ReceiptPendingProduct).where(
            ReceiptPendingProduct.tenant_id == tenant_id,
            ReceiptPendingProduct.receipt_import_id == receipt_import_id,
        )
        if status is not None:
            stmt = stmt.where(ReceiptPendingProduct.status == status)
        rows = self._session.scalars(stmt.order_by(ReceiptPendingProduct.line_index, ReceiptPendingProduct.created_at))
        return tuple(self._pending_product_snapshot(row) for row in rows)

    def list_pending_products_by_document_sha256(
        self,
        *,
        tenant_id: UUID,
        sha256: str,
        status: str | None = "pending",
    ) -> tuple[PendingProductProposalSnapshot, ...]:
        """List staged new-product proposals for the receipt backing a SHA-256 PO."""
        import_id = self.find_import_id_by_document_sha256(tenant_id=tenant_id, sha256=sha256)
        if import_id is None:
            return ()
        return self.list_pending_products(
            tenant_id=tenant_id,
            receipt_import_id=import_id,
            status=status,
        )

    def delete_pending_product(
        self,
        *,
        tenant_id: UUID,
        receipt_import_id: UUID,
        proposal_id: UUID,
    ) -> bool:
        """Remove one pending proposal while the PO is unconfirmed. Returns True if deleted."""
        row = self._session.scalar(
            select(ReceiptPendingProduct).where(
                ReceiptPendingProduct.tenant_id == tenant_id,
                ReceiptPendingProduct.receipt_import_id == receipt_import_id,
                ReceiptPendingProduct.id == proposal_id,
                ReceiptPendingProduct.status == "pending",
            )
        )
        if row is None:
            return False
        self._session.delete(row)
        self._session.flush()
        return True

    def mark_pending_product_materialized(
        self,
        *,
        tenant_id: UUID,
        proposal_id: UUID,
        product_id: UUID,
        item_id: UUID,
    ) -> None:
        """Mark a pending proposal materialized after creating/reusing its catalog rows."""
        self._session.execute(
            update(ReceiptPendingProduct)
            .where(
                ReceiptPendingProduct.tenant_id == tenant_id,
                ReceiptPendingProduct.id == proposal_id,
            )
            .values(
                status="materialized",
                materialized_product_id=product_id,
                materialized_item_id=item_id,
                updated_at=datetime.now(UTC),
            )
        )
        self._session.flush()

    @staticmethod
    def _pending_product_snapshot(row: ReceiptPendingProduct) -> PendingProductProposalSnapshot:
        return PendingProductProposalSnapshot(
            id=row.id,
            receipt_import_id=row.receipt_import_id,
            line_index=row.line_index,
            raw_text=row.raw_text,
            name=row.name,
            item_class=row.item_class,
            base_uom=row.base_uom,
            sack_weight=row.sack_weight,
            bulk_density=row.bulk_density,
            requires_vfd=row.requires_vfd,
            withdrawal_days=row.withdrawal_days,
            storage_condition=row.storage_condition,
            active_ingredient=row.active_ingredient,
            qty_ordered=row.qty_ordered,
            qty_uom=row.qty_uom,
            unit_cost=row.unit_cost,
            currency=row.currency,
            status=row.status,
            materialized_product_id=row.materialized_product_id,
            materialized_item_id=row.materialized_item_id,
            created_by_user_id=row.created_by_user_id,
            created_at=row.created_at,
        )

    def _totals(self, tenant_id: UUID, run_id: UUID) -> tuple[TotalComponentWrite, ...]:
        rows = self._session.scalars(
            select(ReceiptTotalComponent)
            .where(
                ReceiptTotalComponent.tenant_id == tenant_id,
                ReceiptTotalComponent.extraction_run_id == run_id,
            )
            .order_by(ReceiptTotalComponent.page_number)
        )
        return tuple(
            TotalComponentWrite(
                page_number=row.page_number,
                label=row.label,
                scope=row.scope,
                amount_text=row.amount_text,
            )
            for row in rows
        )
