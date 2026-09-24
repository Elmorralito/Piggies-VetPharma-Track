"""Platform invariants: idempotency, outbox, pagination cursors, and scan headroom."""

from piggies_vetpharma_track.domain.platform.cursor import (
    CursorDecodeError,
    decode_cursor,
    encode_cursor,
)
from piggies_vetpharma_track.domain.platform.errors import (
    IdempotencyKeyConflictError,
    IdempotencyKeyMissingError,
    InvalidCursorError,
    PlatformDomainError,
    TenantModuleDisabledError,
    UnknownReferenceCodeError,
)
from piggies_vetpharma_track.domain.platform.scan_headroom import (
    ScanHeadroom,
    evaluate_scan_headroom,
)

__all__ = [
    "CursorDecodeError",
    "IdempotencyKeyConflictError",
    "IdempotencyKeyMissingError",
    "InvalidCursorError",
    "PlatformDomainError",
    "ScanHeadroom",
    "TenantModuleDisabledError",
    "UnknownReferenceCodeError",
    "decode_cursor",
    "encode_cursor",
    "evaluate_scan_headroom",
]
