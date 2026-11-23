"""HTTP routes for derived feed storage weights, hopper fill, and control signals."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from piggies_vetpharma_track.application.use_cases.query_feed_storage import (
    GetFeedControlSignalsCommand,
    GetFeedControlSignalsHandler,
    GetFeedStorageSummaryCommand,
    GetFeedStorageSummaryHandler,
)
from piggies_vetpharma_track.domain.feed_mill import StorageKindWeightBreakdown
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_feed_control_signals_handler,
    get_feed_storage_summary_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.feed_storage import (
    FeedBarnStorageResponse,
    FeedBinItemBalanceResponse,
    FeedBinStorageResponse,
    FeedControlSignalsResponse,
    FeedCountVarianceSignalResponse,
    FeedItemControlSignalResponse,
    FeedOverReceiptSignalResponse,
    FeedSiteStorageResponse,
    FeedStorageSummaryResponse,
    HopperLevelResponse,
    SackDerivedCountResponse,
    StorageKindBreakdownResponse,
)

router = APIRouter(prefix="/v1/feed-storage", tags=["feed-storage"])


def _breakdown(row: StorageKindWeightBreakdown) -> StorageKindBreakdownResponse:
    return StorageKindBreakdownResponse(
        sack_storage_weight=row.sack_storage_weight,
        weight_hopper_weight=row.weight_hopper_weight,
        volume_hopper_weight=row.volume_hopper_weight,
        general_weight=row.general_weight,
        total_weight=row.total_weight,
    )


@router.get("/summary", response_model=FeedStorageSummaryResponse)
def get_feed_storage_summary(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetFeedStorageSummaryHandler, Depends(get_feed_storage_summary_handler)],
    site_id: Annotated[UUID | None, Query()] = None,
    barn_id: Annotated[UUID | None, Query()] = None,
    as_of: Annotated[datetime | None, Query()] = None,
) -> FeedStorageSummaryResponse:
    """Return derived feed weights per site/barn, storage-kind breakdown, and hopper fill levels."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        command=GetFeedStorageSummaryCommand(site_id=site_id, barn_id=barn_id, as_of=as_of),
    )
    return FeedStorageSummaryResponse(
        weight_uom=result.weight_uom,
        totals=_breakdown(result.totals),
        sites=[
            FeedSiteStorageResponse(
                site_id=site.site_id,
                site_code=site.site_code,
                site_name=site.site_name,
                feed_storage_mode=site.feed_storage_mode,
                weight_uom=site.weight_uom,
                breakdown=_breakdown(site.breakdown),
                barns=[
                    FeedBarnStorageResponse(
                        barn_id=barn.barn_id,
                        barn_code=barn.barn_code,
                        barn_name=barn.barn_name,
                        site_id=barn.site_id,
                        effective_feed_storage_mode=barn.effective_feed_storage_mode,
                        inherited_mode=barn.inherited_mode,
                        weight_uom=barn.weight_uom,
                        breakdown=_breakdown(barn.breakdown),
                        bins=[
                            FeedBinStorageResponse(
                                bin_id=bin_row.bin_id,
                                bin_code=bin_row.bin_code,
                                bin_name=bin_row.bin_name,
                                pen_id=bin_row.pen_id,
                                barn_id=bin_row.barn_id,
                                site_id=bin_row.site_id,
                                storage_kind=bin_row.storage_kind,
                                weight_uom=bin_row.weight_uom,
                                total_weight=bin_row.total_weight,
                                items=[
                                    FeedBinItemBalanceResponse(
                                        item_id=item.item_id,
                                        item_code=item.item_code,
                                        item_name=item.item_name,
                                        base_uom=item.base_uom,
                                        weight_in_base_uom=item.weight_in_base_uom,
                                        weight_in_tenant_uom=item.weight_in_tenant_uom,
                                        sack_weight=item.sack_weight,
                                        bulk_density=item.bulk_density,
                                        sack_count=(
                                            SackDerivedCountResponse(
                                                whole_sacks=item.sack_count.whole_sacks,
                                                open_remainder=item.sack_count.open_remainder,
                                                sack_weight=item.sack_count.sack_weight,
                                            )
                                            if item.sack_count is not None
                                            else None
                                        ),
                                    )
                                    for item in bin_row.items
                                ],
                                hopper_level=(
                                    HopperLevelResponse(
                                        capacity=bin_row.hopper_level.capacity,
                                        capacity_uom=bin_row.hopper_level.capacity_uom,
                                        capacity_kind=bin_row.hopper_level.capacity_kind,
                                        level=bin_row.hopper_level.level,
                                        fill_pct=bin_row.hopper_level.fill_pct,
                                        fill_available=bin_row.hopper_level.fill_available,
                                        mixed_items=bin_row.hopper_level.mixed_items,
                                        missing_density_item_ids=list(bin_row.hopper_level.missing_density_item_ids),
                                    )
                                    if bin_row.hopper_level is not None
                                    else None
                                ),
                            )
                            for bin_row in barn.bins
                        ],
                    )
                    for barn in site.barns
                ],
            )
            for site in result.sites
        ],
    )


@router.get("/control", response_model=FeedControlSignalsResponse)
def get_feed_control_signals(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetFeedControlSignalsHandler, Depends(get_feed_control_signals_handler)],
    site_id: Annotated[UUID | None, Query()] = None,
    barn_id: Annotated[UUID | None, Query()] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    as_of: Annotated[datetime | None, Query()] = None,
) -> FeedControlSignalsResponse:
    """Return feed consumption/purchase ratio, cover days, over-receipts, and count variances."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        command=GetFeedControlSignalsCommand(site_id=site_id, barn_id=barn_id, days=days, as_of=as_of),
    )
    return FeedControlSignalsResponse(
        weight_uom=result.weight_uom,
        window_days=result.window_days,
        item_signals=[
            FeedItemControlSignalResponse(
                site_id=row.site_id,
                site_code=row.site_code,
                site_name=row.site_name,
                item_id=row.item_id,
                item_code=row.item_code,
                item_name=row.item_name,
                weight_uom=row.weight_uom,
                on_hand_weight=row.on_hand_weight,
                consumed_weight=row.consumed_weight,
                received_weight=row.received_weight,
                consumption_purchase_ratio=row.consumption_purchase_ratio,
                avg_daily_consumed_weight=row.avg_daily_consumed_weight,
                cover_days=row.cover_days,
            )
            for row in result.item_signals
        ],
        over_receipts=[
            FeedOverReceiptSignalResponse(
                purchase_order_id=row.purchase_order_id,
                po_number=row.po_number,
                line_id=row.line_id,
                line_number=row.line_number,
                site_id=row.site_id,
                site_code=row.site_code,
                site_name=row.site_name,
                item_id=row.item_id,
                item_code=row.item_code,
                item_name=row.item_name,
                weight_uom=row.weight_uom,
                ordered_weight=row.metrics.ordered_weight,
                received_weight=row.metrics.received_weight,
                over_receipt_weight=row.metrics.over_receipt_weight,
                ordered_sacks=row.metrics.ordered_sacks,
                received_sacks=row.metrics.received_sacks,
                over_receipt_sacks=row.metrics.over_receipt_sacks,
            )
            for row in result.over_receipts
        ],
        count_variances=[
            FeedCountVarianceSignalResponse(
                count_id=row.count_id,
                closed_at=row.closed_at,
                site_id=row.site_id,
                barn_id=row.barn_id,
                bin_id=row.bin_id,
                bin_code=row.bin_code,
                item_id=row.item_id,
                item_code=row.item_code,
                item_name=row.item_name,
                weight_uom=row.weight_uom,
                expected_weight=row.expected_weight,
                counted_weight=row.counted_weight,
                variance_weight=row.variance_weight,
                variance_pct=row.variance_pct,
            )
            for row in result.count_variances
        ],
    )
