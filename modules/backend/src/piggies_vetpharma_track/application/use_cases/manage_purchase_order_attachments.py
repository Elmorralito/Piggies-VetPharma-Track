"""Upload, list, download, and remove purchase-order receipt attachments."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.procurement import ProcurementRepository
from piggies_vetpharma_track.application.ports.purchase_order_attachment import (
    AttachmentContent,
    AttachmentMetadata,
    NewAttachment,
    PurchaseOrderAttachmentRepository,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import PROCUREMENT_ORDERS, PROCUREMENT_PO_READ
from piggies_vetpharma_track.domain.procurement.attachment import validate_attachment


@dataclass(frozen=True, slots=True)
class UploadPurchaseOrderAttachmentCommand:
    """Attach one file to a purchase order."""

    purchase_order_id: UUID
    filename: str
    content: bytes


@dataclass(frozen=True, slots=True)
class PurchaseOrderAttachmentRef:
    """Identify one attachment on a purchase order."""

    purchase_order_id: UUID
    attachment_id: UUID


class _AttachmentHandlerBase:  # pylint: disable=too-few-public-methods
    def __init__(
        self,
        *,
        attachments: PurchaseOrderAttachmentRepository,
        procurement: ProcurementRepository,
    ) -> None:
        self._attachments = attachments
        self._procurement = procurement

    def _assert_po_exists(self, *, tenant_id: UUID, purchase_order_id: UUID) -> UUID:
        """Return the PO destination site (raises ``PurchaseOrderNotFoundError``)."""
        return self._procurement.get_purchase_order(
            tenant_id=tenant_id,
            purchase_order_id=purchase_order_id,
        ).destination_site_id


class _AttachmentWriteHandlerBase(_AttachmentHandlerBase):  # pylint: disable=too-few-public-methods
    def __init__(
        self,
        *,
        attachments: PurchaseOrderAttachmentRepository,
        procurement: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        super().__init__(attachments=attachments, procurement=procurement)
        self._authorizer = authorizer
        self._uow = uow

    def _authorize(self, context: AuthContext, *, purchase_order_id: UUID) -> None:
        site_id = self._assert_po_exists(tenant_id=context.tenant_id, purchase_order_id=purchase_order_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=site_id)),
            PROCUREMENT_ORDERS,
        )


class _AttachmentReadHandlerBase(_AttachmentHandlerBase):  # pylint: disable=too-few-public-methods
    def __init__(
        self,
        *,
        attachments: PurchaseOrderAttachmentRepository,
        procurement: ProcurementRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
    ) -> None:
        super().__init__(attachments=attachments, procurement=procurement)
        self._authorizer = authorizer

    def _authorize_read(self, context: AuthContext, *, purchase_order_id: UUID) -> None:
        site_id = self._assert_po_exists(tenant_id=context.tenant_id, purchase_order_id=purchase_order_id)
        self._authorizer.assert_any_permission(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=site_id)),
            tuple(PROCUREMENT_PO_READ),
        )


class UploadPurchaseOrderAttachmentHandler(_AttachmentWriteHandlerBase):
    """Validate type/size from the bytes and store the file (site ledger writers only)."""

    def handle(self, *, context: AuthContext, command: UploadPurchaseOrderAttachmentCommand) -> AttachmentMetadata:
        """function handle."""
        self._authorize(context, purchase_order_id=command.purchase_order_id)
        filename, content_type = validate_attachment(filename=command.filename, data=command.content)
        try:
            result = self._attachments.add(
                tenant_id=context.tenant_id,
                attachment=NewAttachment(
                    purchase_order_id=command.purchase_order_id,
                    filename=filename,
                    content_type=content_type,
                    sha256=hashlib.sha256(command.content).hexdigest(),
                    content=command.content,
                    uploaded_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result


class DeletePurchaseOrderAttachmentHandler(_AttachmentWriteHandlerBase):
    """Remove an attachment (site ledger writers only)."""

    def handle(self, *, context: AuthContext, command: PurchaseOrderAttachmentRef) -> None:
        """function handle."""
        self._authorize(context, purchase_order_id=command.purchase_order_id)
        try:
            self._attachments.delete(
                tenant_id=context.tenant_id,
                purchase_order_id=command.purchase_order_id,
                attachment_id=command.attachment_id,
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise


class ListPurchaseOrderAttachmentsHandler(_AttachmentReadHandlerBase):
    """List attachment metadata for a purchase order the caller may order or receive."""

    def handle(self, *, context: AuthContext, purchase_order_id: UUID) -> tuple[AttachmentMetadata, ...]:
        """Require orders or receive at the PO destination site."""
        self._authorize_read(context, purchase_order_id=purchase_order_id)
        return self._attachments.list_for_purchase_order(
            tenant_id=context.tenant_id,
            purchase_order_id=purchase_order_id,
        )


class GetPurchaseOrderAttachmentHandler(_AttachmentReadHandlerBase):
    """Load one attachment with its bytes."""

    def handle(self, *, context: AuthContext, command: PurchaseOrderAttachmentRef) -> AttachmentContent:
        """Require orders or receive at the PO destination site before returning bytes."""
        self._authorize_read(context, purchase_order_id=command.purchase_order_id)
        return self._attachments.get(
            tenant_id=context.tenant_id,
            purchase_order_id=command.purchase_order_id,
            attachment_id=command.attachment_id,
        )
