"""Port: feed rations and mill batches (FR-2.5 / FR-2.6 / FR-9.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.application.ports.pagination import PageRequest, PageResult


@dataclass(frozen=True, slots=True)
class RationLineInput:
    """class RationLineInput."""

    item_id: UUID
    pct_inclusion: Decimal


@dataclass(frozen=True, slots=True)
class CreateRationRequest:
    """class CreateRationRequest."""

    name: str
    version: int
    target_stage: str
    lines: tuple[RationLineInput, ...]


@dataclass(frozen=True, slots=True)
class RationLineSnapshot:
    """class RationLineSnapshot."""

    line_id: UUID
    item_id: UUID
    pct_inclusion: Decimal


@dataclass(frozen=True, slots=True)
class RationSummary:
    """class RationSummary."""

    id: UUID
    name: str
    version: int
    target_stage: str
    lines: tuple[RationLineSnapshot, ...] = ()


@dataclass(frozen=True, slots=True)
class RationDetail:
    """class RationDetail."""

    id: UUID
    name: str
    version: int
    target_stage: str
    lines: tuple[RationLineSnapshot, ...]


@dataclass(frozen=True, slots=True)
class CreateFeedBatchRequest:
    """class CreateFeedBatchRequest."""

    ration_id: UUID
    lot_code: str
    quantity: Decimal
    quantity_uom: str
    produced_at: datetime


@dataclass(frozen=True, slots=True)
class FeedBatchSnapshot:
    """class FeedBatchSnapshot."""

    id: UUID
    ration_id: UUID
    lot_code: str
    quantity: Decimal
    quantity_uom: str
    produced_at: datetime


class FeedMillRepository(Protocol):
    """Tenant-scoped ration and feed-batch persistence."""

    def list_rations(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[RationSummary]: ...

    def get_ration(
        self,
        *,
        tenant_id: UUID,
        ration_id: UUID,
    ) -> RationDetail: ...

    def create_ration(
        self,
        *,
        tenant_id: UUID,
        request: CreateRationRequest,
    ) -> RationDetail: ...

    def list_batches(
        self,
        *,
        tenant_id: UUID,
        page: PageRequest,
    ) -> PageResult[FeedBatchSnapshot]: ...

    def create_batch(
        self,
        *,
        tenant_id: UUID,
        request: CreateFeedBatchRequest,
    ) -> FeedBatchSnapshot: ...
