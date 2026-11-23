"""HTTP schemas for derived feed storage weights and control signals."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class StorageKindBreakdownResponse(BaseModel):
    """Derived feed weights grouped by storage container kind."""

    model_config = ConfigDict(extra="forbid")

    sack_storage_weight: Decimal
    weight_hopper_weight: Decimal
    volume_hopper_weight: Decimal
    general_weight: Decimal
    total_weight: Decimal


class SackDerivedCountResponse(BaseModel):
    """Derived whole sacks plus open-sack weight remainder."""

    model_config = ConfigDict(extra="forbid")

    whole_sacks: int
    open_remainder: Decimal
    sack_weight: Decimal


class HopperLevelResponse(BaseModel):
    """Derived fill level and percentage in the hopper's fixed capacity UoM."""

    model_config = ConfigDict(extra="forbid")

    capacity: Decimal | None
    capacity_uom: str | None
    capacity_kind: str | None
    level: Decimal | None
    fill_pct: Decimal | None
    fill_available: bool
    mixed_items: int
    missing_density_item_ids: list[UUID] = []


class FeedBinItemBalanceResponse(BaseModel):
    """One feed item held inside a bin."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    item_code: str
    item_name: str
    base_uom: str
    weight_in_base_uom: Decimal
    weight_in_tenant_uom: Decimal
    sack_weight: Decimal | None
    bulk_density: Decimal | None
    sack_count: SackDerivedCountResponse | None = None


class FeedBinStorageResponse(BaseModel):
    """Feed bin summary with items and optional hopper fill level."""

    model_config = ConfigDict(extra="forbid")

    bin_id: UUID
    bin_code: str
    bin_name: str
    pen_id: UUID
    barn_id: UUID
    site_id: UUID
    storage_kind: str
    weight_uom: str
    total_weight: Decimal
    items: list[FeedBinItemBalanceResponse]
    hopper_level: HopperLevelResponse | None = None


class FeedBarnStorageResponse(BaseModel):
    """Per-barn derived feed weight breakdown and bins."""

    model_config = ConfigDict(extra="forbid")

    barn_id: UUID
    barn_code: str
    barn_name: str
    site_id: UUID
    effective_feed_storage_mode: str
    inherited_mode: bool
    weight_uom: str
    breakdown: StorageKindBreakdownResponse
    bins: list[FeedBinStorageResponse]


class FeedSiteStorageResponse(BaseModel):
    """Per-site derived feed weight breakdown and child barns."""

    model_config = ConfigDict(extra="forbid")

    site_id: UUID
    site_code: str
    site_name: str
    feed_storage_mode: str
    weight_uom: str
    breakdown: StorageKindBreakdownResponse
    barns: list[FeedBarnStorageResponse]


class FeedStorageSummaryResponse(BaseModel):
    """Top-level derived feed storage summary."""

    model_config = ConfigDict(extra="forbid")

    weight_uom: str
    totals: StorageKindBreakdownResponse
    sites: list[FeedSiteStorageResponse]


class FeedItemControlSignalResponse(BaseModel):
    """Per-item consumption/purchase ratio and cover days at one site."""

    model_config = ConfigDict(extra="forbid")

    site_id: UUID
    site_code: str
    site_name: str
    item_id: UUID
    item_code: str
    item_name: str
    weight_uom: str
    on_hand_weight: Decimal
    consumed_weight: Decimal
    received_weight: Decimal
    consumption_purchase_ratio: Decimal | None
    avg_daily_consumed_weight: Decimal
    cover_days: Decimal | None


class FeedOverReceiptSignalResponse(BaseModel):
    """Confirmed PO line where received weight/sacks exceeded ordered."""

    model_config = ConfigDict(extra="forbid")

    purchase_order_id: UUID
    po_number: str
    line_id: UUID
    line_number: int
    site_id: UUID
    site_code: str
    site_name: str
    item_id: UUID
    item_code: str
    item_name: str
    weight_uom: str
    ordered_weight: Decimal
    received_weight: Decimal
    over_receipt_weight: Decimal
    ordered_sacks: Decimal | None
    received_sacks: Decimal | None
    over_receipt_sacks: Decimal | None


class FeedCountVarianceSignalResponse(BaseModel):
    """Closed feed inventory count variance against expected ledger weight."""

    model_config = ConfigDict(extra="forbid")

    count_id: UUID
    closed_at: datetime
    site_id: UUID
    barn_id: UUID
    bin_id: UUID
    bin_code: str
    item_id: UUID
    item_code: str
    item_name: str
    weight_uom: str
    expected_weight: Decimal
    counted_weight: Decimal
    variance_weight: Decimal
    variance_pct: Decimal | None


class FeedControlSignalsResponse(BaseModel):
    """Combined derived control signals: ratios, cover days, over-receipts, and count variances."""

    model_config = ConfigDict(extra="forbid")

    weight_uom: str
    window_days: int
    item_signals: list[FeedItemControlSignalResponse]
    over_receipts: list[FeedOverReceiptSignalResponse]
    count_variances: list[FeedCountVarianceSignalResponse]
