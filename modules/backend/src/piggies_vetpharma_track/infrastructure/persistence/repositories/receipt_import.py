"""SQLAlchemy receipt-import repository and Postgres PDF store.

v1 keeps PDF bytes in ``receipt_document_bundle.content`` (same RLS boundary as
purchase-order attachments). ``storage_key`` is server-generated so a later
object-store adapter can replace the bytea column without changing handlers.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, undefer

from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    CompletedExtraction,
    DocumentMetadata,
    ExtractionSummary,
    InvoiceSegmentWrite,
    LeasedExtractionRun,
    LeaseResult,
    LineFragmentWrite,
    PageArtifactWrite,
    ReceiptImportSnapshot,
    StoredDocument,
    TableSegmentWrite,
    TotalComponentWrite,
)
from piggies_vetpharma_track.domain.procurement.errors import SupplierNotFoundError
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    DuplicateReceiptDocumentError,
    ReceiptDestinationMismatchError,
    ReceiptImportNotFoundError,
)
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_APPROVED_FOR_APPLY,
    STATE_CANCELLED,
    STATE_EXTRACTING,
    STATE_FAILED,
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
    STATE_UPLOADED,
    assert_transition,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import PurchaseOrder, Supplier
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptDocumentBundle,
    ReceiptExtractionRun,
    ReceiptImport,
    ReceiptImportLineFragment,
    ReceiptInvoiceSegment,
    ReceiptPageArtifact,
    ReceiptTableSegment,
    ReceiptTotalComponent,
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
    )


def _snapshot(
    row: ReceiptImport,
    document: ReceiptDocumentBundle | None,
    extraction: ExtractionSummary | None = None,
) -> ReceiptImportSnapshot:
    return ReceiptImportSnapshot(
        id=row.id,
        supplier_id=row.supplier_id,
        destination_site_id=row.destination_site_id,
        destination_barn_id=row.destination_barn_id,
        state=row.state,
        document=None if document is None else _stored(document),
        extraction=extraction,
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
        row = self._session.scalar(
            select(ReceiptDocumentBundle)
            .where(
                ReceiptDocumentBundle.tenant_id == tenant_id,
                ReceiptDocumentBundle.storage_key == storage_key,
            )
            .options(undefer(ReceiptDocumentBundle.content))
        )
        if row is None:
            raise ReceiptImportNotFoundError("Receipt document not found")
        return bytes(row.content)


class SqlAlchemyReceiptImportRepository:
    """``ReceiptImportRepository`` adapter."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def require_active_destination(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
    ) -> None:
        """Supplier must exist and be active. Barn must be an active child of the site."""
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
        site = self._session.scalar(
            select(Site.id).where(
                Site.tenant_id == tenant_id,
                Site.id == destination_site_id,
                Site.is_active.is_(True),
                Site.deleted_at.is_(None),
            )
        )
        barn = self._session.scalar(
            select(Barn.id).where(
                Barn.tenant_id == tenant_id,
                Barn.id == destination_barn_id,
                Barn.site_id == destination_site_id,
                Barn.is_active.is_(True),
                Barn.deleted_at.is_(None),
            )
        )
        if site is None or barn is None:
            raise ReceiptDestinationMismatchError(
                details={
                    "destination_site_id": str(destination_site_id),
                    "destination_barn_id": str(destination_barn_id),
                },
            )

    def add(
        self,
        *,
        tenant_id: UUID,
        supplier_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        created_by_user_id: UUID,
    ) -> ReceiptImportSnapshot:
        """Insert an uploaded import with no bundle."""
        row = ReceiptImport(
            tenant_id=tenant_id,
            id=uuid4(),
            supplier_id=supplier_id,
            destination_site_id=destination_site_id,
            destination_barn_id=destination_barn_id,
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
            .where(ReceiptImport.tenant_id == tenant_id)
            .order_by(ReceiptImport.created_at.desc())
            .limit(limit)
        ).all()
        snapshots: list[ReceiptImportSnapshot] = []
        advanced = False
        confirmed = self._confirmed_po_numbers(
            tenant_id=tenant_id,
            po_numbers={document.sha256 for row in rows if (document := self._bundle(tenant_id, row)) is not None},
        )
        for row in rows:
            document = self._bundle(tenant_id, row)
            if document is not None and document.sha256 in confirmed:
                advanced = self._advance_to_approved(row) or advanced
            snapshots.append(_snapshot(row, document, None))
        if advanced:
            self._session.commit()
        return tuple(snapshots)

    def _bundle(self, tenant_id: UUID, row: ReceiptImport) -> ReceiptDocumentBundle | None:
        if row.source_bundle_id is None:
            return None
        return self._session.get(ReceiptDocumentBundle, (tenant_id, row.source_bundle_id))

    def _confirmed_po_numbers(self, *, tenant_id: UUID, po_numbers: set[str]) -> set[str]:
        if not po_numbers:
            return set()
        found = self._session.scalars(
            select(PurchaseOrder.po_number).where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrder.po_number.in_(po_numbers),
                PurchaseOrder.confirmed_at.is_not(None),
                PurchaseOrder.cancelled_at.is_(None),
            )
        ).all()
        return set(found)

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
    ) -> tuple[tuple[UUID, str, str], ...]:
        """Active supplier items used to bind parsed receipt lines."""
        rows = self._session.scalars(
            select(InventoryItem).where(
                InventoryItem.tenant_id == tenant_id,
                InventoryItem.supplier_id == supplier_id,
                InventoryItem.is_active.is_(True),
                InventoryItem.deleted_at.is_(None),
            )
        ).all()
        return tuple((row.id, row.name, row.base_uom) for row in rows)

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

    def cancel(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        """Move an import to ``cancelled`` when the state machine allows it."""
        row = self._session.scalar(
            select(ReceiptImport).where(
                ReceiptImport.tenant_id == tenant_id,
                ReceiptImport.id == receipt_import_id,
            )
        )
        if row is None:
            raise ReceiptImportNotFoundError()
        assert_transition(row.state, STATE_CANCELLED)
        row.state = STATE_CANCELLED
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

    def lease_next(self, *, tenant_id: UUID) -> LeaseResult:
        """Lock one pending run with ``FOR UPDATE SKIP LOCKED`` and mark it running.

        A pending run whose PDF is missing is marked failed so the queue moves on.
        """
        run = self._session.scalar(
            select(ReceiptExtractionRun)
            .where(
                ReceiptExtractionRun.tenant_id == tenant_id,
                ReceiptExtractionRun.status == "pending",
            )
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
        return _snapshot(row, document, self._latest_extraction(tenant_id, row.id))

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
        return _summary(
            run,
            pages=self._pages(tenant_id, run.id),
            invoices=self._invoices(tenant_id, run.id),
            tables=self._tables(tenant_id, run.id),
            lines=self._line_fragments(tenant_id, run.id),
            totals=self._totals(tenant_id, run.id),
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
