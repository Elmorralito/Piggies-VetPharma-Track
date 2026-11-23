"""Location hierarchy HTTP routes (FR-1.3)."""

from __future__ import annotations

from typing import Annotated, TypedDict
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from piggies_vetpharma_track.application.ports.location_tree import (
    BarnNode,
    BinNode,
    PenNode,
    SiteNode,
)
from piggies_vetpharma_track.application.use_cases.manage_locations import (
    ActivateLocationCommand,
    ActivateLocationHandler,
    CreateBarnCommand,
    CreateBarnHandler,
    CreateBinCommand,
    CreateBinHandler,
    CreatePenCommand,
    CreatePenHandler,
    CreateSiteCommand,
    CreateSiteHandler,
    DeactivateLocationCommand,
    DeactivateLocationHandler,
    EnsureBarnDefaultStorageCommand,
    EnsureBarnDefaultStorageHandler,
    GetLocationTreeCommand,
    GetLocationTreeHandler,
    LocationKind,
    UpdateBarnCommand,
    UpdateBarnHandler,
    UpdateBinCommand,
    UpdateBinHandler,
    UpdatePenCommand,
    UpdatePenHandler,
    UpdateSiteCommand,
    UpdateSiteHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.presentation.api.deps import (
    get_activate_location_handler,
    get_auth_context,
    get_create_barn_handler,
    get_create_bin_handler,
    get_create_pen_handler,
    get_create_site_handler,
    get_deactivate_location_handler,
    get_ensure_barn_default_storage_handler,
    get_idempotency_gate,
    get_location_tree_handler,
    get_update_barn_handler,
    get_update_bin_handler,
    get_update_pen_handler,
    get_update_site_handler,
)
from piggies_vetpharma_track.presentation.api.idempotency import IdempotencyGate
from piggies_vetpharma_track.presentation.api.schemas.locations import (
    BarnResponse,
    BinResponse,
    CreateBarnRequest,
    CreateBinRequest,
    CreatePenRequest,
    CreateSiteRequest,
    LocationTreeResponse,
    PenResponse,
    SiteResponse,
    UpdateBarnRequest,
    UpdateBinRequest,
    UpdatePenRequest,
    UpdateSiteRequest,
)

router = APIRouter(prefix="/v1/locations", tags=["locations"])


class _StageKwargs(TypedDict):
    production_stage_id: UUID | None
    production_stage_inherited: bool
    effective_production_stage_id: UUID | None
    production_stage_code: str | None
    production_stage_name: str | None
    production_stage_name_es: str | None
    production_stage_applies_to_all: bool


def _stage_kwargs(node: SiteNode | BarnNode | PenNode | BinNode) -> _StageKwargs:
    return {
        "production_stage_id": node.production_stage_id,
        "production_stage_inherited": node.production_stage_inherited,
        "effective_production_stage_id": node.effective_production_stage_id,
        "production_stage_code": node.production_stage_code,
        "production_stage_name": node.production_stage_name,
        "production_stage_name_es": node.production_stage_name_es,
        "production_stage_applies_to_all": node.production_stage_applies_to_all,
    }


def _bin_response(node: BinNode) -> BinResponse:
    return BinResponse(
        id=node.id,
        code=node.code,
        name=node.name,
        capacity_quantity=node.capacity_quantity,
        capacity_uom=node.capacity_uom,
        is_active=node.is_active,
        storage_kind=node.storage_kind,
        created_at=node.created_at,
        author_email=node.author_email,
        author_display_name=node.author_display_name,
        **_stage_kwargs(node),
    )


def _pen_response(node: PenNode) -> PenResponse:
    return PenResponse(
        id=node.id,
        code=node.code,
        name=node.name,
        is_active=node.is_active,
        bins=[_bin_response(bin_node) for bin_node in node.bins],
        created_at=node.created_at,
        author_email=node.author_email,
        author_display_name=node.author_display_name,
        **_stage_kwargs(node),
    )


def _barn_response(node: BarnNode) -> BarnResponse:
    return BarnResponse(
        id=node.id,
        code=node.code,
        name=node.name,
        is_active=node.is_active,
        pens=[_pen_response(pen) for pen in node.pens],
        feed_storage_mode=node.feed_storage_mode,
        feed_storage_mode_inherited=node.feed_storage_mode_inherited,
        effective_feed_storage_mode=node.effective_feed_storage_mode,
        created_at=node.created_at,
        author_email=node.author_email,
        author_display_name=node.author_display_name,
        **_stage_kwargs(node),
    )


def _site_response(node: SiteNode) -> SiteResponse:
    return SiteResponse(
        id=node.id,
        code=node.code,
        name=node.name,
        timezone=node.timezone,
        country_code=node.country_code,
        is_active=node.is_active,
        barns=[_barn_response(barn) for barn in node.barns],
        feed_storage_mode=node.feed_storage_mode,
        created_at=node.created_at,
        author_email=node.author_email,
        author_display_name=node.author_display_name,
        **_stage_kwargs(node),
    )


@router.get("/tree", response_model=LocationTreeResponse)
def get_location_tree(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[GetLocationTreeHandler, Depends(get_location_tree_handler)],
    include_inactive: Annotated[bool, Query()] = False,
) -> LocationTreeResponse:
    """Return the nested site → barn → pen → bin tree for the tenant."""
    result = handler.handle(
        tenant_id=context.tenant_id,
        command=GetLocationTreeCommand(include_inactive=include_inactive),
    )
    return LocationTreeResponse(sites=[_site_response(site) for site in result.sites])


@router.post("/sites", response_model=SiteResponse, status_code=status.HTTP_201_CREATED)
def create_site(
    body: CreateSiteRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateSiteHandler, Depends(get_create_site_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SiteResponse | JSONResponse:
    """Create a site (authenticated; bootstraps the location tree)."""

    def execute() -> tuple[int, SiteResponse]:
        result = handler.handle(
            context=context,
            command=CreateSiteCommand(
                code=body.code,
                name=body.name,
                timezone=body.timezone,
                country_code=body.country_code,
                production_stage_id=body.production_stage_id,
                feed_storage_mode=body.feed_storage_mode,
            ),
        )
        return status.HTTP_201_CREATED, _site_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/barns", response_model=BarnResponse, status_code=status.HTTP_201_CREATED)
def create_barn(
    body: CreateBarnRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateBarnHandler, Depends(get_create_barn_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BarnResponse | JSONResponse:
    """Create a barn under a site (inventory_manager at that site)."""

    def execute() -> tuple[int, BarnResponse]:
        result = handler.handle(
            context=context,
            command=CreateBarnCommand(
                site_id=body.site_id,
                code=body.code,
                name=body.name,
                production_stage_id=body.production_stage_id,
                feed_storage_mode=body.feed_storage_mode,
            ),
        )
        return status.HTTP_201_CREATED, _barn_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.patch("/sites/{site_id}", response_model=SiteResponse)
def update_site(
    site_id: UUID,
    body: UpdateSiteRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateSiteHandler, Depends(get_update_site_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SiteResponse | JSONResponse:
    """Update site name/code/timezone/country (LOCATIONS_MANAGE at site)."""

    def execute() -> tuple[int, SiteResponse]:
        result = handler.handle(
            context=context,
            command=UpdateSiteCommand(
                site_id=site_id,
                code=body.code or body.name,
                name=body.name,
                timezone=body.timezone,
                country_code=body.country_code,
                production_stage_id=body.production_stage_id,
                set_production_stage="production_stage_id" in body.model_fields_set,
                feed_storage_mode=body.feed_storage_mode,
            ),
        )
        return status.HTTP_200_OK, _site_response(result)

    return gate.run(
        payload={"action": "update_site", "site_id": str(site_id), **body.model_dump(mode="json")},
        execute=execute,
    )


@router.patch("/barns/{barn_id}", response_model=BarnResponse)
def update_barn(
    barn_id: UUID,
    body: UpdateBarnRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateBarnHandler, Depends(get_update_barn_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BarnResponse | JSONResponse:
    """Update barn name/code (LOCATIONS_MANAGE at owning site)."""

    def execute() -> tuple[int, BarnResponse]:
        result = handler.handle(
            context=context,
            command=UpdateBarnCommand(
                barn_id=barn_id,
                code=body.code or body.name,
                name=body.name,
                production_stage_id=body.production_stage_id,
                set_production_stage="production_stage_id" in body.model_fields_set,
                feed_storage_mode=body.feed_storage_mode,
                set_feed_storage_mode="feed_storage_mode" in body.model_fields_set,
            ),
        )
        return status.HTTP_200_OK, _barn_response(result)

    return gate.run(
        payload={"action": "update_barn", "barn_id": str(barn_id), **body.model_dump(mode="json")},
        execute=execute,
    )


@router.patch("/pens/{pen_id}", response_model=PenResponse)
def update_pen(
    pen_id: UUID,
    body: UpdatePenRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdatePenHandler, Depends(get_update_pen_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PenResponse | JSONResponse:
    """Update pen name/code (requires pen/bin hierarchy + LOCATIONS_MANAGE)."""

    def execute() -> tuple[int, PenResponse]:
        result = handler.handle(
            context=context,
            command=UpdatePenCommand(
                pen_id=pen_id,
                code=body.code or body.name,
                name=body.name,
                production_stage_id=body.production_stage_id,
                set_production_stage="production_stage_id" in body.model_fields_set,
            ),
        )
        return status.HTTP_200_OK, _pen_response(result)

    return gate.run(
        payload={"action": "update_pen", "pen_id": str(pen_id), **body.model_dump(mode="json")},
        execute=execute,
    )


@router.patch("/bins/{bin_id}", response_model=BinResponse)
def update_bin(
    bin_id: UUID,
    body: UpdateBinRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[UpdateBinHandler, Depends(get_update_bin_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BinResponse | JSONResponse:
    """Update bin name/code/capacity (requires pen/bin hierarchy + LOCATIONS_MANAGE)."""

    def execute() -> tuple[int, BinResponse]:
        result = handler.handle(
            context=context,
            command=UpdateBinCommand(
                bin_id=bin_id,
                code=body.code or body.name,
                name=body.name,
                capacity_quantity=body.capacity_quantity,
                capacity_uom=body.capacity_uom,
                production_stage_id=body.production_stage_id,
                set_production_stage="production_stage_id" in body.model_fields_set,
                storage_kind=body.storage_kind,
            ),
        )
        return status.HTTP_200_OK, _bin_response(result)

    return gate.run(
        payload={"action": "update_bin", "bin_id": str(bin_id), **body.model_dump(mode="json")},
        execute=execute,
    )


@router.post("/barns/{barn_id}/ensure-default-storage", response_model=BarnResponse)
def ensure_barn_default_storage(
    barn_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[
        EnsureBarnDefaultStorageHandler,
        Depends(get_ensure_barn_default_storage_handler),
    ],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BarnResponse | JSONResponse:
    """Ensure barn has active ``_DEFAULT`` pen+bin so barn-only selection can stock."""

    def execute() -> tuple[int, BarnResponse]:
        result = handler.handle(
            context=context,
            command=EnsureBarnDefaultStorageCommand(barn_id=barn_id),
        )
        return status.HTTP_200_OK, _barn_response(result)

    return gate.run(
        payload={"action": "ensure_default_storage", "barn_id": str(barn_id)},
        execute=execute,
    )


@router.post("/pens", response_model=PenResponse, status_code=status.HTTP_201_CREATED)
def create_pen(
    body: CreatePenRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreatePenHandler, Depends(get_create_pen_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PenResponse | JSONResponse:
    """Create a pen under a barn (inventory_manager at owning site)."""

    def execute() -> tuple[int, PenResponse]:
        result = handler.handle(
            context=context,
            command=CreatePenCommand(
                barn_id=body.barn_id,
                code=body.code,
                name=body.name,
                production_stage_id=body.production_stage_id,
            ),
        )
        return status.HTTP_201_CREATED, _pen_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/bins", response_model=BinResponse, status_code=status.HTTP_201_CREATED)
def create_bin(
    body: CreateBinRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[CreateBinHandler, Depends(get_create_bin_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BinResponse | JSONResponse:
    """Create a bin under a pen (inventory_manager at owning site)."""

    def execute() -> tuple[int, BinResponse]:
        result = handler.handle(
            context=context,
            command=CreateBinCommand(
                pen_id=body.pen_id,
                code=body.code,
                name=body.name,
                capacity_quantity=body.capacity_quantity,
                capacity_uom=body.capacity_uom,
                production_stage_id=body.production_stage_id,
                storage_kind=body.storage_kind,
            ),
        )
        return status.HTTP_201_CREATED, _bin_response(result)

    return gate.run(payload=body.model_dump(mode="json"), execute=execute)


@router.post("/sites/{site_id}/deactivate", response_model=SiteResponse)
def deactivate_site(
    site_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeactivateLocationHandler, Depends(get_deactivate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SiteResponse | JSONResponse:
    """Soft-deactivate a site."""

    def execute() -> tuple[int, SiteResponse]:
        result = handler.handle(
            context=context,
            command=DeactivateLocationCommand(kind=LocationKind.SITE, location_id=site_id),
        )
        assert isinstance(result, SiteNode)
        return status.HTTP_200_OK, _site_response(result)

    return gate.run(
        payload={"kind": LocationKind.SITE.value, "location_id": str(site_id)},
        execute=execute,
    )


@router.post("/barns/{barn_id}/deactivate", response_model=BarnResponse)
def deactivate_barn(
    barn_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeactivateLocationHandler, Depends(get_deactivate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BarnResponse | JSONResponse:
    """Soft-deactivate a barn."""

    def execute() -> tuple[int, BarnResponse]:
        result = handler.handle(
            context=context,
            command=DeactivateLocationCommand(kind=LocationKind.BARN, location_id=barn_id),
        )
        assert isinstance(result, BarnNode)
        return status.HTTP_200_OK, _barn_response(result)

    return gate.run(
        payload={"kind": LocationKind.BARN.value, "location_id": str(barn_id)},
        execute=execute,
    )


@router.post("/pens/{pen_id}/deactivate", response_model=PenResponse)
def deactivate_pen(
    pen_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeactivateLocationHandler, Depends(get_deactivate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PenResponse | JSONResponse:
    """Soft-deactivate a pen."""

    def execute() -> tuple[int, PenResponse]:
        result = handler.handle(
            context=context,
            command=DeactivateLocationCommand(kind=LocationKind.PEN, location_id=pen_id),
        )
        assert isinstance(result, PenNode)
        return status.HTTP_200_OK, _pen_response(result)

    return gate.run(
        payload={"kind": LocationKind.PEN.value, "location_id": str(pen_id)},
        execute=execute,
    )


@router.post("/bins/{bin_id}/deactivate", response_model=BinResponse)
def deactivate_bin(
    bin_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[DeactivateLocationHandler, Depends(get_deactivate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BinResponse | JSONResponse:
    """Soft-deactivate a bin."""

    def execute() -> tuple[int, BinResponse]:
        result = handler.handle(
            context=context,
            command=DeactivateLocationCommand(kind=LocationKind.BIN, location_id=bin_id),
        )
        assert isinstance(result, BinNode)
        return status.HTTP_200_OK, _bin_response(result)

    return gate.run(
        payload={"kind": LocationKind.BIN.value, "location_id": str(bin_id)},
        execute=execute,
    )


@router.post("/sites/{site_id}/activate", response_model=SiteResponse)
def activate_site(
    site_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ActivateLocationHandler, Depends(get_activate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> SiteResponse | JSONResponse:
    """Soft-reactivate a site (barns stay inactive until activated)."""

    def execute() -> tuple[int, SiteResponse]:
        result = handler.handle(
            context=context,
            command=ActivateLocationCommand(kind=LocationKind.SITE, location_id=site_id),
        )
        assert isinstance(result, SiteNode)
        return status.HTTP_200_OK, _site_response(result)

    return gate.run(
        payload={"kind": LocationKind.SITE.value, "action": "activate", "location_id": str(site_id)},
        execute=execute,
    )


@router.post("/barns/{barn_id}/activate", response_model=BarnResponse)
def activate_barn(
    barn_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ActivateLocationHandler, Depends(get_activate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BarnResponse | JSONResponse:
    """Soft-reactivate a barn (pens/bins stay inactive until activated)."""

    def execute() -> tuple[int, BarnResponse]:
        result = handler.handle(
            context=context,
            command=ActivateLocationCommand(kind=LocationKind.BARN, location_id=barn_id),
        )
        assert isinstance(result, BarnNode)
        return status.HTTP_200_OK, _barn_response(result)

    return gate.run(
        payload={"kind": LocationKind.BARN.value, "action": "activate", "location_id": str(barn_id)},
        execute=execute,
    )


@router.post("/pens/{pen_id}/activate", response_model=PenResponse)
def activate_pen(
    pen_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ActivateLocationHandler, Depends(get_activate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> PenResponse | JSONResponse:
    """Soft-reactivate a pen (bins stay inactive until activated)."""

    def execute() -> tuple[int, PenResponse]:
        result = handler.handle(
            context=context,
            command=ActivateLocationCommand(kind=LocationKind.PEN, location_id=pen_id),
        )
        assert isinstance(result, PenNode)
        return status.HTTP_200_OK, _pen_response(result)

    return gate.run(
        payload={"kind": LocationKind.PEN.value, "action": "activate", "location_id": str(pen_id)},
        execute=execute,
    )


@router.post("/bins/{bin_id}/activate", response_model=BinResponse)
def activate_bin(
    bin_id: UUID,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    handler: Annotated[ActivateLocationHandler, Depends(get_activate_location_handler)],
    gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)],
) -> BinResponse | JSONResponse:
    """Soft-reactivate a bin."""

    def execute() -> tuple[int, BinResponse]:
        result = handler.handle(
            context=context,
            command=ActivateLocationCommand(kind=LocationKind.BIN, location_id=bin_id),
        )
        assert isinstance(result, BinNode)
        return status.HTTP_200_OK, _bin_response(result)

    return gate.run(
        payload={"kind": LocationKind.BIN.value, "action": "activate", "location_id": str(bin_id)},
        execute=execute,
    )
