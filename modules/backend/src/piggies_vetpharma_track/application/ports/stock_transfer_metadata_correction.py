"""Ports for transfer search + audited initiated-transfer fixes (phase 2)."""

# pylint: disable=too-many-instance-attributes

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TransferCorrectionSearchHit:
    transfer_id: UUID
    status: str
    item_id: UUID
    item_code: str
    item_name: str
    quantity: Decimal
    quantity_uom: str
    source_bin_id: UUID
    source_bin_code: str
    destination_bin_id: UUID
    destination_bin_code: str
    outbound_transaction_id: UUID | None
    inbound_transaction_id: UUID | None
    can_edit_header: bool
    can_edit_completed_times: bool
    initiated_at: datetime
    completed_at: datetime | None
    source_lot_on_hand: Decimal | None


@dataclass(frozen=True, slots=True)
class TransferCorrectionSearchQuery:
    q: str
    site_ids: tuple[UUID, ...] | None
    limit: int


@dataclass(frozen=True, slots=True)
class CorrectStockTransferMetadataRequest:
    transfer_id: UUID
    reason: str
    destination_bin_id: UUID | None
    initiated_at: datetime | None
    completed_at: datetime | None
    quantity: Decimal | None
    fields: frozenset[str]


@dataclass(frozen=True, slots=True)
class CorrectStockTransferMetadataResult:
    correction_id: UUID
    transfer_id: UUID
    fields_changed: tuple[str, ...]


class StockTransferMetadataCorrectionQuery(Protocol):
    def search(
        self,
        *,
        tenant_id: UUID,
        query: TransferCorrectionSearchQuery,
    ) -> tuple[TransferCorrectionSearchHit, ...]: ...


class StockTransferMetadataCorrector(Protocol):
    def correct(
        self,
        *,
        tenant_id: UUID,
        actor_user_id: UUID | None,
        request: CorrectStockTransferMetadataRequest,
    ) -> CorrectStockTransferMetadataResult: ...
