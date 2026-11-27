"""Port: approve / reject / dispatch replenishment requests (FR-7.2 / FR-7.3)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class ReplenishmentRequestSnapshot:  # pylint: disable=too-many-instance-attributes
    """Immutable view of a replenishment request after a write."""

    request_id: UUID
    stock_policy_id: UUID
    bin_id: UUID
    item_id: UUID
    status: str
    version: int
    suggested_qty: Decimal
    quantity_uom: str
    decided_at: datetime | None
    decided_by_user_id: UUID | None
    dispatched_at: datetime | None
    dispatched_by_user_id: UUID | None


@dataclass(frozen=True, slots=True)
class ApproveReplenishmentRequestRequest:
    """Approve a draft with optimistic version check."""

    request_id: UUID
    expected_version: int
    decided_at: datetime
    decided_by_user_id: UUID


@dataclass(frozen=True, slots=True)
class RejectReplenishmentRequestRequest:
    """Reject a draft with optimistic version check."""

    request_id: UUID
    expected_version: int
    decided_at: datetime
    decided_by_user_id: UUID


@dataclass(frozen=True, slots=True)
class DispatchReplenishmentRequestRequest:
    """Dispatch an approved request (no PO side effect when not approved)."""

    request_id: UUID
    dispatched_at: datetime
    dispatched_by_user_id: UUID


class ReplenishmentRequestWriter(Protocol):
    """Persist request decisions; caller commits the Unit of Work."""

    def get(
        self,
        *,
        tenant_id: UUID,
        request_id: UUID,
    ) -> ReplenishmentRequestSnapshot:
        """Load a request or raise when missing."""

    def list(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
        status: str | None = None,
        site_ids: Collection[UUID] | None = None,
    ) -> PageResult[ReplenishmentRequestSnapshot]:
        """Return one page of requests ordered by (id)."""

    def approve(
        self,
        *,
        tenant_id: UUID,
        request: ApproveReplenishmentRequestRequest,
    ) -> ReplenishmentRequestSnapshot:
        """Approve a draft when ``expected_version`` matches."""

    def reject(
        self,
        *,
        tenant_id: UUID,
        request: RejectReplenishmentRequestRequest,
    ) -> ReplenishmentRequestSnapshot:
        """Reject a draft when ``expected_version`` matches."""

    def dispatch(
        self,
        *,
        tenant_id: UUID,
        request: DispatchReplenishmentRequestRequest,
    ) -> ReplenishmentRequestSnapshot:
        """Mark an approved request as dispatched (state only; no PO create)."""
