"""HTTP schemas for transfer corrections (phase 2)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TransferCorrectionSearchHitResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    outbound_transaction_id: UUID | None = None
    inbound_transaction_id: UUID | None = None
    can_edit_header: bool = False
    can_edit_completed_times: bool = False
    initiated_at: datetime
    completed_at: datetime | None = None
    source_lot_on_hand: Decimal | None = None


class TransferCorrectionSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str
    limit: int
    items: list[TransferCorrectionSearchHitResponse] = Field(default_factory=list)


class CorrectStockTransferMetadataRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transfer_id: UUID
    reason: str = Field(min_length=3, max_length=4000)
    destination_bin_id: UUID | None = None
    initiated_at: datetime | None = None
    completed_at: datetime | None = None
    quantity: Decimal | None = None


class CorrectStockTransferMetadataResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correction_id: UUID
    transfer_id: UUID
    fields_changed: list[str] = Field(default_factory=list)
