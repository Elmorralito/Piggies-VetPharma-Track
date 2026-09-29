"""Port: supplier receipt / invoice files attached to purchase orders."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AttachmentMetadata:  # pylint: disable=too-many-instance-attributes
    """Attachment facts without the file bytes."""

    attachment_id: UUID
    purchase_order_id: UUID
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    uploaded_by_user_id: UUID | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AttachmentContent:
    """Attachment metadata plus the stored bytes."""

    metadata: AttachmentMetadata
    content: bytes


@dataclass(frozen=True, slots=True)
class NewAttachment:
    """Validated upload ready to persist."""

    purchase_order_id: UUID
    filename: str
    content_type: str
    sha256: str
    content: bytes
    uploaded_by_user_id: UUID | None


class PurchaseOrderAttachmentRepository(Protocol):
    """Persist and read purchase-order attachments under tenant RLS."""

    def add(self, *, tenant_id: UUID, attachment: NewAttachment) -> AttachmentMetadata:
        """Store a new attachment."""

    def list_for_purchase_order(self, *, tenant_id: UUID, purchase_order_id: UUID) -> tuple[AttachmentMetadata, ...]:
        """Attachments on one purchase order, oldest first (no bytes loaded)."""

    def get(self, *, tenant_id: UUID, purchase_order_id: UUID, attachment_id: UUID) -> AttachmentContent:
        """Load one attachment with its bytes or raise ``AttachmentNotFoundError``."""

    def delete(self, *, tenant_id: UUID, purchase_order_id: UUID, attachment_id: UUID) -> None:
        """Remove one attachment or raise ``AttachmentNotFoundError``."""
