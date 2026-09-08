"""Port that resolves barn/pen/bin locations to their owning site."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class LocationScopeRef:
    """One location reference used to derive farm/site authorization scope.

    Exactly one of the identifiers must be set. ``site_id`` is already the
    farm/site boundary; deeper nodes resolve upward to their site.
    """

    site_id: UUID | None = None
    barn_id: UUID | None = None
    pen_id: UUID | None = None
    bin_id: UUID | None = None

    def populated_count(self) -> int:
        """How many location identifiers were provided."""
        return sum(value is not None for value in (self.site_id, self.barn_id, self.pen_id, self.bin_id))


class LocationSiteResolver(Protocol):
    """Map a tenant-owned location node to its ``site_id``."""

    def resolve_site_id(self, *, tenant_id: UUID, location: LocationScopeRef) -> UUID:
        """Return the owning site, or raise when the location is missing/invalid."""
