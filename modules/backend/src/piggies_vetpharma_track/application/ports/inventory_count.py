"""Port: open, line-edit, close, and adjust physical inventory counts (FR-6.x)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class CountLineSnapshot:
    """Immutable view of one count line after a write."""

    line_id: UUID
    item_id: UUID
    counted_qty: Decimal
    expected_qty: Decimal | None
    quantity_uom: str
    variance: Decimal | None
    adjustment_transaction_id: UUID | None


@dataclass(frozen=True, slots=True)
class InventoryCountSnapshot:
    """Immutable view of a count header (and optionally its lines)."""

    count_id: UUID
    bin_id: UUID
    status: str
    opened_at: datetime
    closed_at: datetime | None
    lines: tuple[CountLineSnapshot, ...]


@dataclass(frozen=True, slots=True)
class OpenInventoryCountRequest:
    """Create an open count header at a bin."""

    bin_id: UUID
    opened_at: datetime
    actor_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class UpsertInventoryCountLineRequest:
    """Add or replace a counted quantity on an open count."""

    count_id: UUID
    item_id: UUID
    counted_qty: Decimal
    quantity_uom: str


@dataclass(frozen=True, slots=True)
class CloseInventoryCountRequest:
    """Snapshot expected quantities from the ledger and lock the count."""

    count_id: UUID
    closed_at: datetime
    closed_by_user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AdjustInventoryCountLineRequest:
    """Post a non-zero variance adjustment linked to a closed count line."""

    count_id: UUID
    line_id: UUID
    reason_code: str
    approved_by_user_id: UUID
    actor_user_id: UUID
    occurred_at: datetime
    corrects_transaction_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AdjustInventoryCountLineResult:
    """Result of posting a count-sourced ledger adjustment."""

    count: InventoryCountSnapshot
    transaction_id: UUID
    variance: Decimal


class InventoryCountWriter(Protocol):
    """Persist count lifecycle changes; caller commits the Unit of Work."""

    def get(
        self,
        *,
        tenant_id: UUID,
        count_id: UUID,
    ) -> InventoryCountSnapshot:
        """Load a count header (lines optional / empty for authZ)."""

    def list(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
    ) -> PageResult[InventoryCountSnapshot]:
        """Return one page of counts ordered by (opened_at, id)."""

    def open(
        self,
        *,
        tenant_id: UUID,
        request: OpenInventoryCountRequest,
    ) -> InventoryCountSnapshot:
        """Create an open count header."""

    def upsert_line(
        self,
        *,
        tenant_id: UUID,
        request: UpsertInventoryCountLineRequest,
    ) -> InventoryCountSnapshot:
        """Add or replace a counted quantity on an open count."""

    def close(
        self,
        *,
        tenant_id: UUID,
        request: CloseInventoryCountRequest,
    ) -> InventoryCountSnapshot:
        """Snapshot expected quantities from the ledger and lock the count."""

    def adjust_line(
        self,
        *,
        tenant_id: UUID,
        request: AdjustInventoryCountLineRequest,
    ) -> AdjustInventoryCountLineResult:
        """Post a count-sourced ledger adjustment for a closed line."""
