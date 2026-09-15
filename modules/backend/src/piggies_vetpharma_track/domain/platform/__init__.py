"""Platform invariants: idempotency and transactional outbox."""

from piggies_vetpharma_track.domain.platform.errors import (
    IdempotencyKeyConflictError,
    IdempotencyKeyMissingError,
    PlatformDomainError,
)

__all__ = [
    "IdempotencyKeyConflictError",
    "IdempotencyKeyMissingError",
    "PlatformDomainError",
]
