"""Use cases for derived feed storage weight breakdown and control signals."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from piggies_vetpharma_track.application.ports.feed_storage import (
    FeedControlSignalsResult,
    FeedStorageQuery,
    FeedStorageSummaryResult,
)
from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccessResolver
from piggies_vetpharma_track.domain.feed_mill import StorageKindWeightBreakdown
from piggies_vetpharma_track.domain.feed_mill.read_models import _ZERO
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.insights import FactFilter, InsightsFilters, effective_filter


@dataclass(frozen=True, slots=True)
class GetFeedStorageSummaryCommand:
    """Query command for derived per-site/barn feed weights and bin/hopper fill."""

    site_id: UUID | None = None
    barn_id: UUID | None = None
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class GetFeedControlSignalsCommand:
    """Query command for feed ratio, cover days, over-receipt, and count variance signals."""

    site_id: UUID | None = None
    barn_id: UUID | None = None
    days: int = 30
    as_of: datetime | None = None


def _resolve_scope(
    access: InsightsAccessResolver,
    *,
    tenant_id: UUID,
    user_id: UUID,
    site_id: UUID | None,
    barn_id: UUID | None,
) -> FactFilter | None:
    resolved = access.resolve_balance(tenant_id=tenant_id, user_id=user_id)
    if site_id is not None and not resolved.scope.allows_site(site_id):
        raise AuthorizationError(
            message="No access to the stock balance of this farm/site",
            details={"site_id": str(site_id)},
        )
    return effective_filter(
        resolved.scope,
        InsightsFilters(
            site_ids=frozenset({site_id}) if site_id else frozenset(),
            barn_ids=frozenset({barn_id}) if barn_id else frozenset(),
        ),
    )


class GetFeedStorageSummaryHandler:
    """Return site-scoped feed weight totals, storage-kind breakdown, and hopper fill."""

    def __init__(self, *, query: FeedStorageQuery, access: InsightsAccessResolver) -> None:
        self._query = query
        self._access = access

    def handle(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: GetFeedStorageSummaryCommand,
    ) -> FeedStorageSummaryResult:
        """Execute derived feed storage summary over caller's live site/barn horizon."""
        scope = _resolve_scope(
            self._access,
            tenant_id=tenant_id,
            user_id=user_id,
            site_id=command.site_id,
            barn_id=command.barn_id,
        )
        if scope is None:
            return FeedStorageSummaryResult(
                weight_uom="kg",
                totals=StorageKindWeightBreakdown(_ZERO, _ZERO, _ZERO, _ZERO),
                sites=(),
            )
        return self._query.summarize_storage(
            tenant_id=tenant_id,
            scope=scope,
            as_of=command.as_of,
        )


class GetFeedControlSignalsHandler:
    """Return site-scoped feed consumption/purchase ratios, cover days, over-receipts, and count variances."""

    def __init__(self, *, query: FeedStorageQuery, access: InsightsAccessResolver) -> None:
        self._query = query
        self._access = access

    def handle(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        command: GetFeedControlSignalsCommand,
    ) -> FeedControlSignalsResult:
        """Execute derived feed control signal evaluation over caller's horizon."""
        scope = _resolve_scope(
            self._access,
            tenant_id=tenant_id,
            user_id=user_id,
            site_id=command.site_id,
            barn_id=command.barn_id,
        )
        days = max(1, min(command.days, 365))
        if scope is None:
            return FeedControlSignalsResult(
                weight_uom="kg",
                window_days=days,
                item_signals=(),
                over_receipts=(),
                count_variances=(),
            )
        return self._query.control_signals(
            tenant_id=tenant_id,
            scope=scope,
            days=days,
            as_of=command.as_of,
        )
