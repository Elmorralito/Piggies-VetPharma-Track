"""Supplier receipt / invoice attachments on purchase orders."""

from __future__ import annotations

import posixpath

from piggies_vetpharma_track.domain.procurement.errors import InvalidAttachmentError

CONTENT_TYPE_PDF = "application/pdf"
CONTENT_TYPE_JPEG = "image/jpeg"
CONTENT_TYPE_PNG = "image/png"
CONTENT_TYPE_WEBP = "image/webp"
ALLOWED_ATTACHMENT_CONTENT_TYPES: frozenset[str] = frozenset(
    {CONTENT_TYPE_PDF, CONTENT_TYPE_JPEG, CONTENT_TYPE_PNG, CONTENT_TYPE_WEBP}
)
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_ATTACHMENT_FILENAME_LENGTH = 255


def sniff_content_type(data: bytes) -> str | None:
    """Identify an allowed type from magic bytes; the client-declared type is never trusted."""
    if data.startswith(b"%PDF-"):
        return CONTENT_TYPE_PDF
    if data.startswith(b"\xff\xd8\xff"):
        return CONTENT_TYPE_JPEG
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return CONTENT_TYPE_PNG
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return CONTENT_TYPE_WEBP
    return None


def normalize_attachment_filename(filename: str) -> str:
    """Strip any path components and control characters from a client filename."""
    base = posixpath.basename(filename.replace("\\", "/"))
    cleaned = "".join(char for char in base if char.isprintable()).strip()
    if not cleaned:
        raise InvalidAttachmentError("Attachment filename is required")
    return cleaned[-MAX_ATTACHMENT_FILENAME_LENGTH:]


def validate_attachment(*, filename: str, data: bytes) -> tuple[str, str]:
    """Return ``(normalized_filename, sniffed_content_type)`` or raise ``InvalidAttachmentError``."""
    name = normalize_attachment_filename(filename)
    if not data:
        raise InvalidAttachmentError("Attachment is empty")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise InvalidAttachmentError(
            "Attachment exceeds the size limit",
            details={"max_bytes": MAX_ATTACHMENT_BYTES, "size_bytes": len(data)},
        )
    content_type = sniff_content_type(data)
    if content_type is None:
        raise InvalidAttachmentError(
            "Attachment must be a PDF, JPEG, PNG, or WebP file",
            details={"allowed": sorted(ALLOWED_ATTACHMENT_CONTENT_TYPES)},
        )
    return name, content_type
