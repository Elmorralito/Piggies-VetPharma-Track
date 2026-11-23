"""Ports for derived per-site/barn feed storage weight read models and control signals."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from piggies_vetpharma_track.domain.feed_mill import (
    HopperLevelSummary,
    OverReceiptMetric,
    SackDerivedCount,
    StorageKindWeightBreakdown,
)
from piggies_vetpharma_track.domain.insights import FactFilter


@dataclass(frozen=True, slots=True)
class FeedBinItemBalance:  # pylint: disable=too-many-instance-attributes
    """One feed item held inside a bin, expressed in its base UoM and tenant weight UoM."""

    item_id: UUID
    item_code: str
    item_name: str
    base_uom: str
    weight_in_base_uom: Decimal
    weight_in_tenant_uom: Decimal
    sack_weight: Decimal | None
    bulk_density: Decimal | None
    sack_count: SackDerivedCount | None


@dataclass(frozen=True, slots=True)
class FeedBinStorageSnapshot:  # pylint: disable=too-many-instance-attributes
    """One bin holding feed or configured for feed storage."""

    bin_id: UUID
    bin_code: str
    bin_name: str
    pen_id: UUID
    barn_id: UUID
    site_id: UUID
    storage_kind: str
    weight_uom: str
    total_weight: Decimal
    items: tuple[FeedBinItemBalance, ...]
    hopper_level: HopperLevelSummary | None = None


@dataclass(frozen=True, slots=True)
class FeedBarnStorageSummary:  # pylint: disable=too-many-instance-attributes
    """Derived feed weights and bin breakdown for one barn."""

    barn_id: UUID
    barn_code: str
    barn_name: str
    site_id: UUID
    effective_feed_storage_mode: str
    inherited_mode: bool
    weight_uom: str
    breakdown: StorageKindWeightBreakdown
    bins: tuple[FeedBinStorageSnapshot, ...]


@dataclass(frozen=True, slots=True)
class FeedSiteStorageSummary:  # pylint: disable=too-many-instance-attributes
    """Derived feed weights, storage breakdown, and child barns for one site."""

    site_id: UUID
    site_code: str
    site_name: str
    feed_storage_mode: str
    weight_uom: str
    breakdown: StorageKindWeightBreakdown
    barns: tuple[FeedBarnStorageSummary, ...]


@dataclass(frozen=True, slots=True)
class FeedStorageSummaryResult:
    """Tenant-scoped feed storage summary derived purely from ledger facts."""

    weight_uom: str
    totals: StorageKindWeightBreakdown
    sites: tuple[FeedSiteStorageSummary, ...]


@dataclass(frozen=True, slots=True)
class FeedItemControlSignal:  # pylint: disable=too-many-instance-attributes
    """Derived consumption/purchase ratio and cover days for one feed item at one site."""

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


@dataclass(frozen=True, slots=True)
class FeedOverReceiptSignal:  # pylint: disable=too-many-instance-attributes
    """Confirmed PO line where received weight/sacks diverged from ordered."""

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
    metrics: OverReceiptMetric


@dataclass(frozen=True, slots=True)
class FeedCountVarianceSignal:  # pylint: disable=too-many-instance-attributes
    """Closed feed inventory count line showing weight variance against expected ledger sum."""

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


@dataclass(frozen=True, slots=True)
class FeedControlSignalsResult:
    """Excess, consumption/purchase ratio, cover days, over-receipts, and count variances."""

    weight_uom: str
    window_days: int
    item_signals: tuple[FeedItemControlSignal, ...]
    over_receipts: tuple[FeedOverReceiptSignal, ...]
    count_variances: tuple[FeedCountVarianceSignal, ...]


class FeedStorageQuery(Protocol):
    """Derived ledger queries for feed storage read models and control signals."""

    def summarize_storage(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        as_of: datetime | None = None,
    ) -> FeedStorageSummaryResult:
        """Return per-site/barn feed weight breakdown and bin/hopper fill state."""

    def control_signals(
        self,
        *,
        tenant_id: UUID,
        scope: FactFilter,
        days: int = 30,
        as_of: datetime | None = None,
    ) -> FeedControlSignalsResult:
        """Return ratio, cover days, over-receipts (sacks + weight), and count variances."""
