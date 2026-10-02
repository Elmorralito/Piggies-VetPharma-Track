"""Unified operational search HTTP route."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from piggies_vetpharma_track.application.use_cases.search_everything import (
    SearchEverythingCommand,
    SearchEverythingHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_auth_context,
    get_search_everything_handler,
)
from piggies_vetpharma_track.presentation.api.schemas.search import (
    GlobalSearchHitResponse,
    GlobalSearchResponse,
)

router = APIRouter(prefix="/v1/search", tags=["search"])


@router.get("", response_model=GlobalSearchResponse)
def search_everything(
    *,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[SearchEverythingHandler, Depends(get_search_everything_handler)],
    kinds: Annotated[list[str] | None, Query()] = None,
    bin_id: Annotated[UUID | None, Query()] = None,
    site_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> GlobalSearchResponse:
    """Search txns, items, purchase orders, and requests with one free-text query.

    Kind words in ``q`` (``txn``, ``item``, ``po``, ``request``, ``consume``…)
    narrow the kinds; ``kinds`` does the same explicitly. Structured filters
    (``author:``, ``created:``, ``deleted:``) only narrow further — they never
    widen access. Results always stay within the caller's *live* site-role
    grants (reloaded per request, not JWT role_codes): ``bin_id`` biases
    ordering toward the working location and ``site_id`` narrows to one
    granted site. Empty grants or empty kind scopes fail closed.
    """
    result = handler.handle(
        context,
        SearchEverythingCommand(
            q=q,
            kinds=tuple(kinds or ()),
            bin_id=bin_id,
            site_id=site_id,
            limit=limit,
        ),
    )
    return GlobalSearchResponse(
        q=q.strip(),
        kinds=list(result.kinds),
        bin_id=result.bin_id,
        site_id=site_id,
        site_ids=None if result.site_ids is None else list(result.site_ids),
        limit=limit,
        items=[
            GlobalSearchHitResponse(
                kind=hit.kind,
                id=hit.id,
                title=hit.title,
                subtitle=hit.subtitle,
                occurred_at=hit.occurred_at,
                status=hit.status,
                site_id=hit.site_id,
                item_id=hit.item_id,
                bin_id=hit.bin_id,
                quantity=hit.quantity,
                quantity_uom=hit.quantity_uom,
                actor_email=hit.actor_email,
                actor_display_name=hit.actor_display_name,
                flags=list(hit.flags),
            )
            for hit in result.items
        ],
    )
