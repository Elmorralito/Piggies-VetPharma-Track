"""Create a receipt import and attach its original PDF. No stock side effects."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.orchestrator import (
    NoOpReceiptExtractionDispatcher,
    ReceiptExtractionDispatcher,
)
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    DocumentMetadata,
    DocumentStore,
    EligibleReceiptBin,
    ReceiptImportRepository,
    ReceiptImportSnapshot,
    StoredDocument,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import RECEIPTS_READ, RECEIPTS_WRITE
from piggies_vetpharma_track.domain.procurement.attachment import CONTENT_TYPE_PDF
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    IllegalImportTransitionError,
    ReceiptImportCancelForbiddenError,
    ReceiptImportNotFoundError,
    ReceiptImportStateConflictError,
)
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_CANCELLED,
    STATE_EXTRACTING,
    STATE_FAILED,
    STATE_NEEDS_REVIEW,
    STATE_UPLOADED,
)
from piggies_vetpharma_track.domain.receipt_intelligence.pdf_document import validate_receipt_pdf


@dataclass(frozen=True, slots=True)
class CreateReceiptImportCommand:
    """Intake context that a PDF cannot safely supply."""

    supplier_id: UUID
    destination_site_id: UUID
    destination_barn_id: UUID
    intake_context: str = "general"
    destination_bin_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AttachReceiptDocumentCommand:
    """Original PDF bytes for an existing uploaded import."""

    receipt_import_id: UUID
    filename: str
    content: bytes


class CreateReceiptImportHandler:
    """Open an ``uploaded`` draft after supplier, site, and barn checks."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, command: CreateReceiptImportCommand) -> ReceiptImportSnapshot:
        """Create the draft. Does not store a PDF or any inventory fact."""
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=command.destination_site_id)),
            RECEIPTS_WRITE,
        )
        try:
            self._repo.require_active_destination(
                tenant_id=context.tenant_id,
                supplier_id=command.supplier_id,
                destination_site_id=command.destination_site_id,
                destination_barn_id=command.destination_barn_id,
                destination_bin_id=command.destination_bin_id,
                intake_context=command.intake_context,
            )
            result = self._repo.add(
                tenant_id=context.tenant_id,
                supplier_id=command.supplier_id,
                destination_site_id=command.destination_site_id,
                destination_barn_id=command.destination_barn_id,
                created_by_user_id=context.user_id,
                intake_context=command.intake_context,
                destination_bin_id=command.destination_bin_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


class ListReceiptImportsHandler:
    """Inbox of stored PDFs. Extraction lines load when one import is opened."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, limit: int = 50) -> tuple[ReceiptImportSnapshot, ...]:
        """Return imports whose destination site the caller may read."""
        visible: list[ReceiptImportSnapshot] = []
        for snapshot in self._repo.list_recent(tenant_id=context.tenant_id, limit=limit):
            try:
                self._authorizer.assert_ledger_write(
                    context,
                    AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
                    RECEIPTS_READ,
                )
            except AuthorizationError:
                continue
            visible.append(snapshot)
        return tuple(visible)


class GetReceiptImportHandler:
    """Read one import for an inventory manager at its destination site."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Return the import after a live site-grant check."""
        snapshot = self._repo.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            RECEIPTS_READ,
        )
        return snapshot


class AttachReceiptDocumentHandler:
    """Store the original PDF and queue extraction. Does not post stock."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        documents: DocumentStore,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        extraction_dispatcher: ReceiptExtractionDispatcher | None = None,
    ) -> None:
        self._repo = repo
        self._documents = documents
        self._authorizer = authorizer
        self._uow = uow
        self._extraction_dispatcher = extraction_dispatcher or NoOpReceiptExtractionDispatcher()

    def handle(self, *, context: AuthContext, command: AttachReceiptDocumentCommand) -> ReceiptImportSnapshot:
        """Validate the PDF, persist bytes, and queue a pending extraction run."""
        try:
            current = self._repo.get_for_update(
                tenant_id=context.tenant_id,
                receipt_import_id=command.receipt_import_id,
            )
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=current.destination_site_id)),
                RECEIPTS_WRITE,
            )
            if current.state != STATE_UPLOADED or current.document is not None:
                raise ReceiptImportStateConflictError(
                    details={"state": current.state, "has_document": current.document is not None},
                )
            filename, page_count = validate_receipt_pdf(filename=command.filename, data=command.content)
            stored = self._documents.put_pdf(
                tenant_id=context.tenant_id,
                content=command.content,
                metadata=DocumentMetadata(
                    original_filename=filename,
                    mime_type=CONTENT_TYPE_PDF,
                    byte_size=len(command.content),
                    page_count=page_count,
                    sha256=hashlib.sha256(command.content).hexdigest(),
                    uploaded_by_user_id=context.user_id,
                ),
            )
            self._repo.attach_bundle(
                tenant_id=context.tenant_id,
                receipt_import_id=command.receipt_import_id,
                document=stored,
            )
            self._repo.queue_extraction(
                tenant_id=context.tenant_id,
                receipt_import_id=command.receipt_import_id,
            )
            result = self._repo.get(
                tenant_id=context.tenant_id,
                receipt_import_id=command.receipt_import_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            self._cancel_empty_draft(
                tenant_id=context.tenant_id,
                receipt_import_id=command.receipt_import_id,
                user_id=context.user_id,
            )
            raise
        self._extraction_dispatcher.enqueue_receipt_extraction(
            tenant_id=context.tenant_id,
            receipt_import_id=command.receipt_import_id,
        )
        return result

    def _cancel_empty_draft(self, *, tenant_id: UUID, receipt_import_id: UUID, user_id: UUID) -> None:
        """Delete an uploaded import that never received a PDF so a failed attach cannot linger."""
        try:
            self._uow.rebind_tenant_rls(tenant_id)
            current = self._repo.get(tenant_id=tenant_id, receipt_import_id=receipt_import_id)
            if current.state != STATE_UPLOADED or current.document is not None:
                return
            self._repo.cancel(tenant_id=tenant_id, receipt_import_id=receipt_import_id, cancelled_by_user_id=user_id)
            self._uow.commit_durable()
            self._uow.rebind_tenant_rls(tenant_id)
        except Exception:
            self._uow.rollback()


_REQUEUE_STATES = frozenset({STATE_NEEDS_REVIEW, STATE_FAILED, STATE_UPLOADED})


class CancelReceiptImportHandler:
    """Remove an import before it is finalized, including its PDF. Does not post stock."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        documents: DocumentStore,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._documents = documents
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Delete the import and its file when the state machine allows cancellation."""
        storage_key: str | None = None
        try:
            current = self._repo.get_for_update(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=current.destination_site_id)),
                RECEIPTS_WRITE,
            )
            # Site write is not enough: deleting another operator's PDF/import is uploader- or admin-only.
            if current.created_by_user_id != context.user_id and not has_tenant_admin(context.site_role_grants):
                raise ReceiptImportCancelForbiddenError()
            if current.document is not None:
                storage_key = current.document.storage_key
            try:
                self._repo.cancel(
                    tenant_id=context.tenant_id,
                    receipt_import_id=receipt_import_id,
                    cancelled_by_user_id=context.user_id,
                )
            except IllegalImportTransitionError as exc:
                raise ReceiptImportStateConflictError(details={"state": current.state}) from exc
            result = replace(current, state=STATE_CANCELLED, document=None, extraction=None)
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        # After durable DB purge: best-effort object delete (orphan is preferable to missing bytes).
        if storage_key is not None:
            self._documents.delete_pdf(tenant_id=context.tenant_id, storage_key=storage_key)
        return result


class ReopenReceiptImportHandler:
    """Reopen approver-cancelled evidence by re-parsing the PDF. Does not post stock."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        extraction_dispatcher: ReceiptExtractionDispatcher | None = None,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow
        self._extraction_dispatcher = extraction_dispatcher or NoOpReceiptExtractionDispatcher()

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Revive the draft order and re-queue extraction from ``cancelled_by_approver``."""
        try:
            current = self._repo.get_for_update(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=current.destination_site_id)),
                RECEIPTS_WRITE,
            )
            if current.created_by_user_id != context.user_id and not has_tenant_admin(context.site_role_grants):
                raise ReceiptImportCancelForbiddenError()
            try:
                result = self._repo.reopen_after_approver_cancel(
                    tenant_id=context.tenant_id,
                    receipt_import_id=receipt_import_id,
                )
            except IllegalImportTransitionError as exc:
                raise ReceiptImportStateConflictError(details={"state": current.state}) from exc
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        self._extraction_dispatcher.enqueue_receipt_extraction(
            tenant_id=context.tenant_id,
            receipt_import_id=receipt_import_id,
        )
        return result


class ChangeReceiptSupplierHandler:
    """Correct the supplier on a receipt that is still in review or waiting for approval."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(self, *, context: AuthContext, receipt_import_id: UUID, supplier_id: UUID) -> ReceiptImportSnapshot:
        """Update the receipt and its unconfirmed order. Does not post stock."""
        try:
            current = self._repo.get_for_update(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=current.destination_site_id)),
                RECEIPTS_WRITE,
            )
            result = self._repo.set_supplier(
                tenant_id=context.tenant_id,
                receipt_import_id=receipt_import_id,
                supplier_id=supplier_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


class ChangeReceiptDestinationHandler:
    """Correct the destination site/barn while the receipt is still in review or pending approval."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        receipt_import_id: UUID,
        destination_site_id: UUID,
        destination_barn_id: UUID,
        destination_bin_id: UUID | None = None,
    ) -> ReceiptImportSnapshot:
        """Update the receipt and its unconfirmed order. Does not post stock."""
        try:
            current = self._repo.get_for_update(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=current.destination_site_id)),
                RECEIPTS_WRITE,
            )
            if destination_site_id != current.destination_site_id:
                self._authorizer.assert_ledger_write(
                    context,
                    AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=destination_site_id)),
                    RECEIPTS_WRITE,
                )
            result = self._repo.set_destination(
                tenant_id=context.tenant_id,
                receipt_import_id=receipt_import_id,
                destination_site_id=destination_site_id,
                destination_barn_id=destination_barn_id,
                destination_bin_id=destination_bin_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


class ListEligibleReceiptBinsHandler:
    """List mode-filtered destination bins valid for a receipt import's site/barn."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer

    def handle(
        self,
        *,
        context: AuthContext,
        receipt_import_id: UUID,
        barn_id: UUID | None = None,
    ) -> tuple[EligibleReceiptBin, ...]:
        """Return active bins matching the effective feed storage mode at the destination."""
        snapshot = self._repo.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            RECEIPTS_READ,
        )
        return self._repo.list_eligible_bins(
            tenant_id=context.tenant_id,
            site_id=snapshot.destination_site_id,
            barn_id=barn_id,
            intake_context=snapshot.intake_context,
        )


class GetReceiptDocumentContentHandler:
    """Authorized download of the original PDF. The storage key is not returned."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        documents: DocumentStore,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        self._repo = repo
        self._documents = documents
        self._authorizer = authorizer

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> tuple[StoredDocument, bytes]:
        """Return the original bytes after a live site-grant check."""
        snapshot = self._repo.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=snapshot.destination_site_id)),
            RECEIPTS_READ,
        )
        if snapshot.document is None:
            raise ReceiptImportNotFoundError("Receipt document not found")
        content = self._documents.open(tenant_id=context.tenant_id, storage_key=snapshot.document.storage_key)
        return snapshot.document, content


class RequestExtractionHandler:
    """Queue another read of a stored PDF. Does not post stock."""

    def __init__(
        self,
        *,
        repo: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
        extraction_dispatcher: ReceiptExtractionDispatcher | None = None,
    ) -> None:
        self._repo = repo
        self._authorizer = authorizer
        self._uow = uow
        self._extraction_dispatcher = extraction_dispatcher or NoOpReceiptExtractionDispatcher()

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> ReceiptImportSnapshot:
        """Re-queue from review or failure. An in-flight run returns the current snapshot."""
        queued = False
        try:
            current = self._repo.get_for_update(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            self._authorizer.assert_ledger_write(
                context,
                AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=current.destination_site_id)),
                RECEIPTS_WRITE,
            )
            if current.state == STATE_EXTRACTING:
                result = self._repo.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
                self._uow.commit()
                return result
            if current.state not in _REQUEUE_STATES or current.document is None:
                raise ReceiptImportStateConflictError(
                    details={"state": current.state, "has_document": current.document is not None},
                )
            self._repo.queue_extraction(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            result = self._repo.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
            self._uow.commit()
            queued = True
        except Exception:
            self._uow.rollback()
            raise
        if queued:
            self._extraction_dispatcher.enqueue_receipt_extraction(
                tenant_id=context.tenant_id,
                receipt_import_id=receipt_import_id,
            )
        return result
