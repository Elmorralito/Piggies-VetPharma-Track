"""Unified operational search across ledger, catalog, procurement, and requests."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.application.ports.global_search import (
    GlobalSearchHit,
    GlobalSearchQuery,
    GlobalSearchSource,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import (
    LocationScopeRef,
    LocationSiteResolver,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.tenant_settings_repository import TenantSettingsRepository
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.errors import LocationScopeError
from piggies_vetpharma_track.domain.search import (
    KIND_REPLENISHMENT_REQUEST,
    SEARCH_KINDS,
    SiteScope,
    granted_site_ids,
    is_site_within_scope,
    narrow_scope,
    parse_global_search_query,
    site_scope_for_kind,
)


@dataclass(frozen=True, slots=True)
class SearchEverythingCommand:
    """Free-text query with optional kind restriction and location scoping.

    ``bin_id`` only *biases* ordering toward the working location and is
    ignored when that bin lies outside the caller's access horizon.
    ``site_id`` is a hard filter that can narrow, never widen, that horizon.
    """

    q: str
    kinds: tuple[str, ...] = ()
    bin_id: UUID | None = None
    site_id: UUID | None = None
    limit: int = 20


@dataclass(frozen=True, slots=True)
class SearchEverythingResult:
    """Hits interleaved by kind plus the kinds actually searched."""

    kinds: tuple[str, ...]
    items: tuple[GlobalSearchHit, ...]
    # Sites the caller may read from (``None`` = tenant-wide); lets clients
    # explain why a working location yielded nothing.
    site_ids: tuple[UUID, ...] | None = None
    bin_id: UUID | None = None


def _resolve_kinds(*, requested: set[str], implied: set[str]) -> set[str]:
    """Explicit ``kinds`` win; query hints narrow them; neither means all kinds."""
    if requested and implied:
        return (requested & implied) or requested
    if requested:
        return set(requested)
    if implied:
        return set(implied)
    return set(SEARCH_KINDS)


def _interleave(buckets: Sequence[Sequence[GlobalSearchHit]], limit: int) -> tuple[GlobalSearchHit, ...]:
    """Round-robin across kinds so one noisy kind cannot crowd out the rest."""
    merged: list[GlobalSearchHit] = []
    cursors = [0] * len(buckets)
    while len(merged) < limit:
        progressed = False
        for index, bucket in enumerate(buckets):
            if cursors[index] >= len(bucket):
                continue
            merged.append(bucket[cursors[index]])
            cursors[index] += 1
            progressed = True
            if len(merged) >= limit:
                break
        if not progressed:
            break
    return tuple(merged)


class SearchEverythingHandler:
    """Resolve scope from live grants, fan out to sources, merge results."""

    def __init__(
        self,
        *,
        sources: Sequence[GlobalSearchSource],
        grants: SiteRoleGrantRepository,
        settings: TenantSettingsRepository,
        locations: LocationSiteResolver,
    ) -> None:
        self._sources = tuple(sources)
        self._grants = grants
        self._settings = settings
        self._locations = locations

    def _safe_bin_id(
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID | None,
        horizon: SiteScope,
    ) -> UUID | None:
        """Keep the working-bin bias only when the bin sits inside ``horizon``."""
        if bin_id is None:
            return None
        try:
            site_id = self._locations.resolve_site_id(
                tenant_id=tenant_id,
                location=LocationScopeRef(bin_id=bin_id),
            )
        except LocationScopeError:
            return None
        return bin_id if is_site_within_scope(horizon, site_id=site_id) else None

    def handle(self, context: AuthContext, command: SearchEverythingCommand) -> SearchEverythingResult:
        """function handle."""
        parts = parse_global_search_query(command.q)
        if not parts.residual_q and parts.exact_id is None and not parts.kinds:
            return SearchEverythingResult(kinds=(), items=())

        requested = {kind for kind in command.kinds if kind in SEARCH_KINDS}
        implied = set(parts.kinds)
        kinds = _resolve_kinds(requested=requested, implied=implied)

        tenant_settings = self._settings.get(tenant_id=context.tenant_id)
        if not tenant_settings.replenishment_module_enabled:
            kinds.discard(KIND_REPLENISHMENT_REQUEST)
        if not kinds:
            return SearchEverythingResult(kinds=(), items=())

        live: tuple[SiteRoleGrant, ...] = self._grants.list_for_user(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
        )
        horizon: SiteScope = None if has_tenant_admin(live) else granted_site_ids(live)
        if horizon is not None and not horizon:
            # No grants at all: nothing is searchable, fail closed.
            return SearchEverythingResult(kinds=tuple(sorted(kinds)), items=(), site_ids=())

        bin_id = self._safe_bin_id(tenant_id=context.tenant_id, bin_id=command.bin_id, horizon=horizon)
        limit = max(1, min(command.limit, 50))

        buckets: list[Sequence[GlobalSearchHit]] = []
        for source in self._sources:
            if source.kind not in kinds:
                continue
            scope = narrow_scope(site_scope_for_kind(live, kind=source.kind), site_id=command.site_id)
            if scope is not None and not scope:
                continue
            # A kind-only query (e.g. "po") has an empty residual: sources list recent rows.
            buckets.append(
                source.search(
                    tenant_id=context.tenant_id,
                    query=GlobalSearchQuery(
                        q=parts.residual_q,
                        bin_id=bin_id,
                        site_ids=scope,
                        limit=limit,
                    ),
                )
            )

        return SearchEverythingResult(
            kinds=tuple(sorted(kinds)),
            items=_interleave(buckets, limit),
            site_ids=narrow_scope(horizon, site_id=command.site_id),
            bin_id=bin_id,
        )
