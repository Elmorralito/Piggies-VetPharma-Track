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


def _hits_within_scope(
    hits: Sequence[GlobalSearchHit],
    *,
    scope: SiteScope,
) -> tuple[GlobalSearchHit, ...]:
    """Defense in depth: drop any site-tagged hit outside the kind's access scope.

    Catalog rows may omit ``site_id`` (tenant-wide masters); those pass. Structured
    filters (``author:``, ``created:``, ``deleted:``) must never surface a row
    the caller could not open on the dedicated screen for that kind.
    """
    if scope is None:
        return tuple(hits)
    allowed = set(scope)
    return tuple(hit for hit in hits if hit.site_id is None or hit.site_id in allowed)


class SearchEverythingHandler:
    """Resolve scope from *live* site-role grants, fan out to sources, merge results.

    Authorization is never taken from JWT ``role_codes``: grants are re-loaded
    per request so revoked access cannot linger in search. Empty kind scopes and
    empty grant horizons fail closed (no source call). Author/date/deleted
    filters only narrow residual text — they cannot widen site or kind access.
    """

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

    def handle(  # pylint: disable=too-many-locals
        self, context: AuthContext, command: SearchEverythingCommand
    ) -> SearchEverythingResult:
        """function handle."""
        parts = parse_global_search_query(command.q)
        has_author = parts.author_is_me or bool(parts.author_q)
        has_dates = bool(parts.created_bounds) or bool(parts.deleted_bounds) or parts.deleted_presence is not None
        if not parts.residual_q and parts.exact_id is None and not parts.kinds and not has_author and not has_dates:
            return SearchEverythingResult(kinds=(), items=())

        requested = {kind for kind in command.kinds if kind in SEARCH_KINDS}
        implied = set(parts.kinds)
        kinds = _resolve_kinds(requested=requested, implied=implied)

        tenant_settings = self._settings.get(tenant_id=context.tenant_id)
        if not tenant_settings.replenishment_module_enabled:
            kinds.discard(KIND_REPLENISHMENT_REQUEST)
        if not kinds:
            return SearchEverythingResult(kinds=(), items=())

        # Live grants only — never AuthContext.role_codes (display / JWT cache).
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
        author_user_id = context.user_id if parts.author_is_me else None
        author_q = None if parts.author_is_me else parts.author_q

        buckets: list[Sequence[GlobalSearchHit]] = []
        for source in self._sources:
            if source.kind not in kinds:
                continue
            # Kind role matrix ∩ optional site filter; empty ⇒ skip (fail closed).
            scope = narrow_scope(site_scope_for_kind(live, kind=source.kind), site_id=command.site_id)
            if scope is not None and not scope:
                continue
            # A kind-only query (e.g. "po") has an empty residual: sources list recent rows.
            raw_hits = source.search(
                tenant_id=context.tenant_id,
                query=GlobalSearchQuery(
                    q=parts.residual_q,
                    bin_id=bin_id,
                    site_ids=scope,
                    author_user_id=author_user_id,
                    author_q=author_q,
                    created_bounds=parts.created_bounds,
                    deleted_bounds=parts.deleted_bounds,
                    deleted_presence=parts.deleted_presence,
                    limit=limit,
                ),
            )
            buckets.append(_hits_within_scope(raw_hits, scope=scope))

        return SearchEverythingResult(
            kinds=tuple(sorted(kinds)),
            items=_interleave(buckets, limit),
            site_ids=narrow_scope(horizon, site_id=command.site_id),
            bin_id=bin_id,
        )
