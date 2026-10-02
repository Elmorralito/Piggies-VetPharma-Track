"""Purchase-order receipt attachment schemas (base64 over the JSON BFF)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from piggies_vetpharma_track.domain.procurement.attachment import (
    MAX_ATTACHMENT_BYTES,
    MAX_ATTACHMENT_FILENAME_LENGTH,
)

# base64 inflates by 4/3; allow padding headroom above the decoded byte limit.
_MAX_BASE64_CHARS = (MAX_ATTACHMENT_BYTES * 4) // 3 + 16


class UploadAttachmentRequestBody(BaseModel):
    """One file; the server sniffs the real type from the decoded bytes."""

    filename: str = Field(min_length=1, max_length=1024)
    content_base64: str = Field(min_length=1, max_length=_MAX_BASE64_CHARS)


class AttachmentResponse(BaseModel):
    """Attachment metadata."""

    attachment_id: UUID
    purchase_order_id: UUID
    filename: str = Field(max_length=MAX_ATTACHMENT_FILENAME_LENGTH)
    content_type: str
    size_bytes: int
    sha256: str
    uploaded_by_user_id: UUID | None
    created_at: datetime


class AttachmentListResponse(BaseModel):
    """Attachments on one purchase order."""

    items: list[AttachmentResponse]


class AttachmentDeletedResponse(BaseModel):
    """Acknowledges a removed attachment."""

    attachment_id: UUID


class AttachmentContentResponse(AttachmentResponse):
    """Metadata plus the file bytes as base64."""

    content_base64: str
