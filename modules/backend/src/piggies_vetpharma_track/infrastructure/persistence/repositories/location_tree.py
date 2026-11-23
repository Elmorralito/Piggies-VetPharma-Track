"""SQLAlchemy adapter: location hierarchy tree reads and writes (FR-1.3)."""

# pylint: disable=too-many-lines

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.location_tree import (
    BarnNode,
    BinNode,
    LocationTreeResult,
    PenNode,
    SiteNode,
    StageFields,
)
from piggies_vetpharma_track.domain.catalog.errors import InvalidStageApplicabilityError
from piggies_vetpharma_track.domain.feed_mill import (
    BIN_STORAGE_GENERAL,
    BIN_STORAGE_HOPPER,
    assert_bin_kind_allowed_for_mode,
    assert_hopper_capacity_valid,
    assert_mode_allows_active_bin_kinds,
    normalize_bin_storage_kind,
    normalize_feed_storage_mode,
    resolve_effective_storage_mode,
)
from piggies_vetpharma_track.domain.location.errors import (
    DEFAULT_BIN_CODE,
    DEFAULT_PEN_CODE,
    DuplicateLocationCodeError,
    HopperUnitImmutableError,
    LocationNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.author_lookup import AuthorLabel, author_of, load_authors
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import ProductionStage
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)


def _mark_deleted(row: Site | Barn | Pen | Bin) -> None:
    row.is_active = False
    if row.deleted_at is None:
        row.deleted_at = datetime.now(tz=UTC)


def _mark_active(row: Site | Barn | Pen | Bin) -> None:
    row.is_active = True
    row.deleted_at = None


def _author_fields(authors: dict[UUID, AuthorLabel], user_id: UUID | None) -> tuple[str | None, str | None]:
    author = author_of(authors, user_id)
    if author is None:
        return None, None
    return author


def _stage_fields(
    own_id: UUID | None,
    stages: dict[UUID, ProductionStage],
    parent: StageFields | None = None,
) -> StageFields:
    """Own stage wins; otherwise inherit the parent's effective stage."""
    own = stages.get(own_id) if own_id is not None else None
    if own is not None:
        return StageFields(
            production_stage_id=own.id,
            production_stage_inherited=False,
            effective_production_stage_id=own.id,
            production_stage_code=own.code,
            production_stage_name=own.name,
            production_stage_name_es=own.name_es,
            production_stage_applies_to_all=own.applies_to_all,
        )
    if parent is not None and parent.effective_production_stage_id is not None:
        return StageFields(
            production_stage_id=None,
            production_stage_inherited=True,
            effective_production_stage_id=parent.effective_production_stage_id,
            production_stage_code=parent.production_stage_code,
            production_stage_name=parent.production_stage_name,
            production_stage_name_es=parent.production_stage_name_es,
            production_stage_applies_to_all=parent.production_stage_applies_to_all,
        )
    return StageFields(production_stage_id=None, production_stage_inherited=False)


def _apply_stage(kwargs: dict[str, Any], stage: StageFields) -> dict[str, Any]:
    kwargs.update(
        production_stage_id=stage.production_stage_id,
        production_stage_inherited=stage.production_stage_inherited,
        effective_production_stage_id=stage.effective_production_stage_id,
        production_stage_code=stage.production_stage_code,
        production_stage_name=stage.production_stage_name,
        production_stage_name_es=stage.production_stage_name_es,
        production_stage_applies_to_all=stage.production_stage_applies_to_all,
    )
    return kwargs


def _site_node(
    row: Site,
    *,
    barns: tuple[BarnNode, ...] = (),
    authors: dict[UUID, AuthorLabel] | None = None,
    stage: StageFields | None = None,
) -> SiteNode:
    email, name = _author_fields(authors or {}, row.created_by_user_id)
    fields = stage or StageFields()
    return SiteNode(
        **_apply_stage(
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "timezone": row.timezone,
                "country_code": row.country_code,
                "is_active": row.is_active,
                "barns": barns,
                "feed_storage_mode": row.feed_storage_mode,
                "created_at": row.created_at,
                "author_email": email,
                "author_display_name": name,
            },
            fields,
        )
    )


def _barn_node(
    row: Barn,
    *,
    pens: tuple[PenNode, ...] = (),
    authors: dict[UUID, AuthorLabel] | None = None,
    stage: StageFields | None = None,
    site_mode: str = "both",
) -> BarnNode:
    email, name = _author_fields(authors or {}, row.created_by_user_id)
    fields = stage or StageFields()
    effective_mode, mode_inherited = resolve_effective_storage_mode(
        site_mode=site_mode,
        barn_mode=row.feed_storage_mode,
    )
    return BarnNode(
        **_apply_stage(
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "is_active": row.is_active,
                "pens": pens,
                "feed_storage_mode": row.feed_storage_mode,
                "feed_storage_mode_inherited": mode_inherited,
                "effective_feed_storage_mode": effective_mode,
                "created_at": row.created_at,
                "author_email": email,
                "author_display_name": name,
            },
            fields,
        )
    )


def _pen_node(
    row: Pen,
    *,
    bins: tuple[BinNode, ...] = (),
    authors: dict[UUID, AuthorLabel] | None = None,
    stage: StageFields | None = None,
) -> PenNode:
    email, name = _author_fields(authors or {}, row.created_by_user_id)
    fields = stage or StageFields()
    return PenNode(
        **_apply_stage(
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "is_active": row.is_active,
                "bins": bins,
                "created_at": row.created_at,
                "author_email": email,
                "author_display_name": name,
            },
            fields,
        )
    )


def _bin_node(
    row: Bin,
    *,
    authors: dict[UUID, AuthorLabel] | None = None,
    stage: StageFields | None = None,
) -> BinNode:
    email, name = _author_fields(authors or {}, row.created_by_user_id)
    fields = stage or StageFields()
    return BinNode(
        **_apply_stage(
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "capacity_quantity": row.capacity_quantity,
                "capacity_uom": row.capacity_uom,
                "is_active": row.is_active,
                "storage_kind": row.storage_kind,
                "created_at": row.created_at,
                "author_email": email,
                "author_display_name": name,
            },
            fields,
        )
    )


def _map_integrity(exc: IntegrityError, *, details: dict[str, str]) -> None:
    """Translate unique-code violations; re-raise unrelated integrity failures."""
    message = str(exc.orig or exc).lower()
    if "unique" in message or "duplicate" in message:
        raise DuplicateLocationCodeError(details=details) from exc
    raise exc


class SqlAlchemyLocationTreeQuery:
    """Load sites → barns → pens → bins and nest them in Python."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_tree(  # pylint: disable=too-many-locals
        self,
        *,
        tenant_id: UUID,
        include_inactive: bool = False,
    ) -> LocationTreeResult:
        """function get_tree."""
        sites_stmt = select(Site).where(Site.tenant_id == tenant_id)
        if not include_inactive:
            sites_stmt = sites_stmt.where(Site.is_active.is_(True))
        sites_stmt = sites_stmt.order_by(Site.code.asc(), Site.id.asc())
        sites = list(self._session.execute(sites_stmt).scalars().all())
        if not sites:
            return LocationTreeResult(sites=())

        site_ids = [site.id for site in sites]

        barns_stmt = select(Barn).where(
            Barn.tenant_id == tenant_id,
            Barn.site_id.in_(site_ids),
        )
        if not include_inactive:
            barns_stmt = barns_stmt.where(Barn.is_active.is_(True))
        barns_stmt = barns_stmt.order_by(Barn.code.asc(), Barn.id.asc())
        barns = list(self._session.execute(barns_stmt).scalars().all())
        barn_ids = [barn.id for barn in barns]

        pens: list[Pen] = []
        if barn_ids:
            pens_stmt = select(Pen).where(
                Pen.tenant_id == tenant_id,
                Pen.barn_id.in_(barn_ids),
            )
            if not include_inactive:
                pens_stmt = pens_stmt.where(Pen.is_active.is_(True))
            pens_stmt = pens_stmt.order_by(Pen.code.asc(), Pen.id.asc())
            pens = list(self._session.execute(pens_stmt).scalars().all())
        pen_ids = [pen.id for pen in pens]

        bins: list[Bin] = []
        if pen_ids:
            bins_stmt = select(Bin).where(
                Bin.tenant_id == tenant_id,
                Bin.pen_id.in_(pen_ids),
            )
            if not include_inactive:
                bins_stmt = bins_stmt.where(Bin.is_active.is_(True))
            bins_stmt = bins_stmt.order_by(Bin.code.asc(), Bin.id.asc())
            bins = list(self._session.execute(bins_stmt).scalars().all())

        authors = load_authors(
            self._session,
            tenant_id=tenant_id,
            user_ids=[
                *[site.created_by_user_id for site in sites],
                *[barn.created_by_user_id for barn in barns],
                *[pen.created_by_user_id for pen in pens],
                *[bin_row.created_by_user_id for bin_row in bins],
            ],
        )
        stage_ids = {
            stage_id
            for stage_id in (
                *[site.production_stage_id for site in sites],
                *[barn.production_stage_id for barn in barns],
                *[pen.production_stage_id for pen in pens],
                *[bin_row.production_stage_id for bin_row in bins],
            )
            if stage_id is not None
        }
        stages: dict[UUID, ProductionStage] = {}
        if stage_ids:
            stage_rows = self._session.scalars(
                select(ProductionStage).where(
                    ProductionStage.tenant_id == tenant_id,
                    ProductionStage.id.in_(stage_ids),
                )
            ).all()
            stages = {row.id: row for row in stage_rows}

        site_stage: dict[UUID, StageFields] = {
            site.id: _stage_fields(site.production_stage_id, stages) for site in sites
        }
        barn_stage: dict[UUID, StageFields] = {
            barn.id: _stage_fields(barn.production_stage_id, stages, site_stage.get(barn.site_id)) for barn in barns
        }
        pen_stage: dict[UUID, StageFields] = {
            pen.id: _stage_fields(pen.production_stage_id, stages, barn_stage.get(pen.barn_id)) for pen in pens
        }
        bin_stage: dict[UUID, StageFields] = {
            row.id: _stage_fields(row.production_stage_id, stages, pen_stage.get(row.pen_id)) for row in bins
        }

        bins_by_pen: dict[UUID, list[BinNode]] = defaultdict(list)
        for row in bins:
            bins_by_pen[row.pen_id].append(
                _bin_node(row, authors=authors, stage=bin_stage.get(row.id)),
            )

        pens_by_barn: dict[UUID, list[PenNode]] = defaultdict(list)
        for pen in pens:
            pens_by_barn[pen.barn_id].append(
                _pen_node(
                    pen,
                    bins=tuple(bins_by_pen.get(pen.id, ())),
                    authors=authors,
                    stage=pen_stage.get(pen.id),
                ),
            )

        site_by_id = {site.id: site for site in sites}
        barns_by_site: dict[UUID, list[BarnNode]] = defaultdict(list)
        for barn in barns:
            site_row = site_by_id.get(barn.site_id)
            barns_by_site[barn.site_id].append(
                _barn_node(
                    barn,
                    pens=tuple(pens_by_barn.get(barn.id, ())),
                    authors=authors,
                    stage=barn_stage.get(barn.id),
                    site_mode=site_row.feed_storage_mode if site_row is not None else "both",
                ),
            )

        return LocationTreeResult(
            sites=tuple(
                _site_node(
                    site,
                    barns=tuple(barns_by_site.get(site.id, ())),
                    authors=authors,
                    stage=site_stage.get(site.id),
                )
                for site in sites
            ),
        )


class SqlAlchemyLocationWriter:
    """Create and soft-deactivate site → barn → pen → bin nodes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _stage_row(
        self,
        *,
        tenant_id: UUID,
        stage_id: UUID | None,
        allow_inactive_id: UUID | None = None,
    ) -> ProductionStage | None:
        if stage_id is None:
            return None
        row = self._session.scalar(
            select(ProductionStage).where(
                ProductionStage.tenant_id == tenant_id,
                ProductionStage.id == stage_id,
            )
        )
        if row is None or (not row.is_active and row.id != allow_inactive_id):
            raise InvalidStageApplicabilityError(details={"production_stage_id": str(stage_id)})
        return row

    def _load_stages(self, tenant_id: UUID, *ids: UUID | None) -> dict[UUID, ProductionStage]:
        wanted = {stage_id for stage_id in ids if stage_id is not None}
        if not wanted:
            return {}
        rows = self._session.scalars(
            select(ProductionStage).where(
                ProductionStage.tenant_id == tenant_id,
                ProductionStage.id.in_(wanted),
            )
        ).all()
        return {row.id: row for row in rows}

    def _uom_type_code(self, *, tenant_id: UUID, code: str | None) -> str | None:
        cleaned = (code or "").strip()
        if not cleaned:
            return None
        repo = SqlAlchemyUomCatalogRepository(self._session)
        unit = repo.get_unit_by_code(tenant_id=tenant_id, code=cleaned)
        if unit is None:
            repo.seed_defaults(tenant_id=tenant_id)
            unit = repo.get_unit_by_code(tenant_id=tenant_id, code=cleaned)
        if unit is None or not unit.is_active:
            return None
        return unit.type_code

    def _effective_barn_mode(self, *, tenant_id: UUID, barn: Barn) -> str:
        site = self._require_site(tenant_id=tenant_id, site_id=barn.site_id)
        mode, _ = resolve_effective_storage_mode(
            site_mode=site.feed_storage_mode,
            barn_mode=barn.feed_storage_mode,
        )
        return mode

    def _site_out(self, row: Site) -> SiteNode:
        stages = self._load_stages(row.tenant_id, row.production_stage_id)
        return _site_node(row, stage=_stage_fields(row.production_stage_id, stages))

    def _barn_out(self, row: Barn) -> BarnNode:
        site = self._require_site(tenant_id=row.tenant_id, site_id=row.site_id)
        stages = self._load_stages(row.tenant_id, row.production_stage_id, site.production_stage_id)
        parent = _stage_fields(site.production_stage_id, stages)
        return _barn_node(
            row,
            stage=_stage_fields(row.production_stage_id, stages, parent),
            site_mode=site.feed_storage_mode,
        )

    def _pen_out(self, row: Pen) -> PenNode:
        barn = self._require_barn(tenant_id=row.tenant_id, barn_id=row.barn_id)
        site = self._require_site(tenant_id=row.tenant_id, site_id=barn.site_id)
        stages = self._load_stages(
            row.tenant_id,
            row.production_stage_id,
            barn.production_stage_id,
            site.production_stage_id,
        )
        site_stage = _stage_fields(site.production_stage_id, stages)
        barn_stage = _stage_fields(barn.production_stage_id, stages, site_stage)
        return _pen_node(row, stage=_stage_fields(row.production_stage_id, stages, barn_stage))

    def _bin_out(self, row: Bin) -> BinNode:
        pen = self._require_pen(tenant_id=row.tenant_id, pen_id=row.pen_id)
        barn = self._require_barn(tenant_id=row.tenant_id, barn_id=pen.barn_id)
        site = self._require_site(tenant_id=row.tenant_id, site_id=barn.site_id)
        stages = self._load_stages(
            row.tenant_id,
            row.production_stage_id,
            pen.production_stage_id,
            barn.production_stage_id,
            site.production_stage_id,
        )
        site_stage = _stage_fields(site.production_stage_id, stages)
        barn_stage = _stage_fields(barn.production_stage_id, stages, site_stage)
        pen_stage = _stage_fields(pen.production_stage_id, stages, barn_stage)
        return _bin_node(row, stage=_stage_fields(row.production_stage_id, stages, pen_stage))

    def create_site(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        timezone: str = "UTC",
        country_code: str | None = None,
        created_by_user_id: UUID | None = None,
        production_stage_id: UUID | None = None,
        feed_storage_mode: str = "both",
    ) -> SiteNode:
        """function create_site."""
        mode = normalize_feed_storage_mode(feed_storage_mode, allow_none=False)
        assert mode is not None
        stage = self._stage_row(tenant_id=tenant_id, stage_id=production_stage_id)
        row = Site(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=code,
            name=name,
            timezone=timezone,
            country_code=country_code,
            feed_storage_mode=mode,
            is_active=True,
            created_by_user_id=created_by_user_id,
            production_stage_id=None if stage is None else stage.id,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"code": code})
        return self._site_out(row)

    def create_barn(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        code: str,
        name: str,
        created_by_user_id: UUID | None = None,
        production_stage_id: UUID | None = None,
        feed_storage_mode: str | None = None,
    ) -> BarnNode:
        """function create_barn."""
        self._require_site(tenant_id=tenant_id, site_id=site_id)
        mode = normalize_feed_storage_mode(feed_storage_mode, allow_none=True)
        stage = self._stage_row(tenant_id=tenant_id, stage_id=production_stage_id)
        row = Barn(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            site_id=site_id,
            code=code,
            name=name,
            feed_storage_mode=mode,
            is_active=True,
            created_by_user_id=created_by_user_id,
            production_stage_id=None if stage is None else stage.id,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"site_id": str(site_id), "code": code})
        return self._barn_out(row)

    def create_pen(
        self,
        *,
        tenant_id: UUID,
        barn_id: UUID,
        code: str,
        name: str,
        created_by_user_id: UUID | None = None,
        production_stage_id: UUID | None = None,
    ) -> PenNode:
        """function create_pen."""
        self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
        stage = self._stage_row(tenant_id=tenant_id, stage_id=production_stage_id)
        row = Pen(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            barn_id=barn_id,
            code=code,
            name=name,
            is_active=True,
            created_by_user_id=created_by_user_id,
            production_stage_id=None if stage is None else stage.id,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"barn_id": str(barn_id), "code": code})
        return self._pen_out(row)

    def create_bin(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        pen_id: UUID,
        code: str,
        name: str,
        capacity_quantity: Decimal | None = None,
        capacity_uom: str | None = None,
        created_by_user_id: UUID | None = None,
        production_stage_id: UUID | None = None,
        storage_kind: str = BIN_STORAGE_GENERAL,
    ) -> BinNode:
        """Create a bin inside a pen and validate feed storage kind + hopper capacity."""
        pen = self._require_pen(tenant_id=tenant_id, pen_id=pen_id)
        kind = normalize_bin_storage_kind(storage_kind)
        assert_bin_kind_allowed_for_mode(
            storage_kind=kind,
            effective_mode=self._effective_barn_mode(
                tenant_id=tenant_id,
                barn=self._require_barn(tenant_id=tenant_id, barn_id=pen.barn_id),
            ),
        )
        cap_uom = capacity_uom.strip() if capacity_uom is not None and capacity_uom.strip() else None
        self._validate_hopper_capacity(
            tenant_id=tenant_id,
            storage_kind=kind,
            capacity_quantity=capacity_quantity,
            capacity_uom=cap_uom,
        )
        row = Bin(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            pen_id=pen_id,
            code=code,
            name=name,
            storage_kind=kind,
            capacity_quantity=capacity_quantity,
            capacity_uom=cap_uom,
            is_active=True,
            created_by_user_id=created_by_user_id,
            production_stage_id=getattr(
                self._stage_row(tenant_id=tenant_id, stage_id=production_stage_id),
                "id",
                None,
            ),
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"pen_id": str(pen_id), "code": code})
        return self._bin_out(row)

    def ensure_barn_default_storage(self, *, tenant_id: UUID, barn_id: UUID) -> BarnNode:
        """Ensure the barn has an active ``_DEFAULT`` pen + bin for stock ops."""
        row = self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
        self._restore_default_storage(tenant_id=tenant_id, barn_id=row.id)
        self._session.flush()
        return self._barn_out(row)

    def deactivate_site(self, *, tenant_id: UUID, site_id: UUID) -> SiteNode:
        """Soft-deactivate a site and cascade to descendant barns/pens/bins."""
        row = self._require_site(tenant_id=tenant_id, site_id=site_id)
        _mark_deleted(row)
        barns = list(
            self._session.execute(select(Barn).where(Barn.tenant_id == tenant_id, Barn.site_id == site_id)).scalars()
        )
        for barn in barns:
            self._deactivate_barn_tree(tenant_id=tenant_id, barn=barn)
        self._session.flush()
        return self._site_out(row)

    def deactivate_barn(self, *, tenant_id: UUID, barn_id: UUID) -> BarnNode:
        """Soft-deactivate a barn and cascade to pens/bins."""
        row = self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
        self._deactivate_barn_tree(tenant_id=tenant_id, barn=row)
        self._session.flush()
        return self._barn_out(row)

    def deactivate_pen(self, *, tenant_id: UUID, pen_id: UUID) -> PenNode:
        """Soft-deactivate a pen and cascade to bins."""
        row = self._require_pen(tenant_id=tenant_id, pen_id=pen_id)
        self._deactivate_pen_tree(tenant_id=tenant_id, pen=row)
        self._session.flush()
        return self._pen_out(row)

    def deactivate_bin(self, *, tenant_id: UUID, bin_id: UUID) -> BinNode:
        """Soft-deactivate a bin."""
        row = self._require_bin(tenant_id=tenant_id, bin_id=bin_id)
        _mark_deleted(row)
        self._session.flush()
        return self._bin_out(row)

    def activate_site(self, *, tenant_id: UUID, site_id: UUID) -> SiteNode:
        """Soft-reactivate a site only (barns stay as-is)."""
        row = self._require_site(tenant_id=tenant_id, site_id=site_id)
        _mark_active(row)
        self._session.flush()
        return self._site_out(row)

    def activate_barn(self, *, tenant_id: UUID, barn_id: UUID) -> BarnNode:
        """Soft-reactivate a barn and restore auto-managed default storage if present.

        Deactivate cascades pens/bins. In simple hierarchy mode those defaults are
        hidden from the UI, so barn activate must restore ``_DEFAULT`` pen/bin or
        the barn cannot be selected in the workbench top bar.
        """
        row = self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
        _mark_active(row)
        self._restore_default_storage(tenant_id=tenant_id, barn_id=row.id)
        self._session.flush()
        return self._barn_out(row)

    def activate_pen(self, *, tenant_id: UUID, pen_id: UUID) -> PenNode:
        """Soft-reactivate a pen and restore auto-managed default bin if present."""
        row = self._require_pen(tenant_id=tenant_id, pen_id=pen_id)
        _mark_active(row)
        self._restore_default_bins(tenant_id=tenant_id, pen_id=row.id)
        self._session.flush()
        return self._pen_out(row)

    def activate_bin(self, *, tenant_id: UUID, bin_id: UUID) -> BinNode:
        """Soft-reactivate a bin."""
        row = self._require_bin(tenant_id=tenant_id, bin_id=bin_id)
        pen = self._require_pen(tenant_id=tenant_id, pen_id=row.pen_id)
        barn = self._require_barn(tenant_id=tenant_id, barn_id=pen.barn_id)
        effective_mode = self._effective_barn_mode(tenant_id=tenant_id, barn=barn)
        assert_bin_kind_allowed_for_mode(storage_kind=row.storage_kind, effective_mode=effective_mode)
        _mark_active(row)
        self._session.flush()
        return self._bin_out(row)

    def update_site(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        code: str,
        name: str,
        timezone: str,
        country_code: str | None,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
        feed_storage_mode: str | None = None,
    ) -> SiteNode:
        """Update site identity, locale, and optional production stage / feed storage mode."""
        row = self._require_site(tenant_id=tenant_id, site_id=site_id)
        if feed_storage_mode is not None:
            row.feed_storage_mode = self._validated_site_mode_change(
                tenant_id=tenant_id,
                site_id=site_id,
                feed_storage_mode=feed_storage_mode,
            )
        row.code = code
        row.name = name
        row.timezone = timezone
        row.country_code = country_code
        if set_production_stage:
            stage = self._stage_row(
                tenant_id=tenant_id,
                stage_id=production_stage_id,
                allow_inactive_id=row.production_stage_id,
            )
            row.production_stage_id = None if stage is None else stage.id
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"site_id": str(site_id), "code": code})
        return self._site_out(row)

    def update_barn(
        self,
        *,
        tenant_id: UUID,
        barn_id: UUID,
        code: str,
        name: str,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
        feed_storage_mode: str | None = None,
        set_feed_storage_mode: bool = False,
    ) -> BarnNode:
        """Update barn code/name and, when requested, its production stage / feed storage mode."""
        row = self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
        if set_feed_storage_mode:
            row.feed_storage_mode = self._validated_barn_mode_change(
                tenant_id=tenant_id,
                barn=row,
                feed_storage_mode=feed_storage_mode,
            )
        row.code = code
        row.name = name
        if set_production_stage:
            stage = self._stage_row(
                tenant_id=tenant_id,
                stage_id=production_stage_id,
                allow_inactive_id=row.production_stage_id,
            )
            row.production_stage_id = None if stage is None else stage.id
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"barn_id": str(barn_id), "code": code})
        return self._barn_out(row)

    def update_pen(
        self,
        *,
        tenant_id: UUID,
        pen_id: UUID,
        code: str,
        name: str,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
    ) -> PenNode:
        """Update pen code/name and optional production stage."""
        row = self._require_pen(tenant_id=tenant_id, pen_id=pen_id)
        row.code = code
        row.name = name
        if set_production_stage:
            stage = self._stage_row(
                tenant_id=tenant_id,
                stage_id=production_stage_id,
                allow_inactive_id=row.production_stage_id,
            )
            row.production_stage_id = None if stage is None else stage.id
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"pen_id": str(pen_id), "code": code})
        return self._pen_out(row)

    def update_bin(  # pylint: disable=too-many-arguments
        self,
        *,
        tenant_id: UUID,
        bin_id: UUID,
        code: str,
        name: str,
        capacity_quantity: Decimal | None = None,
        capacity_uom: str | None = None,
        production_stage_id: UUID | None = None,
        set_production_stage: bool = False,
        storage_kind: str | None = None,
    ) -> BinNode:
        """Update bin identity, capacity, storage_kind, and optional production stage."""
        row = self._require_bin(tenant_id=tenant_id, bin_id=bin_id)
        new_kind = normalize_bin_storage_kind(storage_kind) if storage_kind is not None else row.storage_kind
        cap_uom = capacity_uom.strip() if capacity_uom is not None and capacity_uom.strip() else None

        self._assert_hopper_unit_mutable(tenant_id=tenant_id, row=row, new_kind=new_kind, cap_uom=cap_uom)
        assert_bin_kind_allowed_for_mode(
            storage_kind=new_kind,
            effective_mode=self._effective_barn_mode(
                tenant_id=tenant_id,
                barn=self._require_barn(
                    tenant_id=tenant_id,
                    barn_id=self._require_pen(tenant_id=tenant_id, pen_id=row.pen_id).barn_id,
                ),
            ),
        )
        self._validate_hopper_capacity(
            tenant_id=tenant_id,
            storage_kind=new_kind,
            capacity_quantity=capacity_quantity,
            capacity_uom=cap_uom,
        )

        row.code = code
        row.name = name
        row.storage_kind = new_kind
        row.capacity_quantity = capacity_quantity
        row.capacity_uom = cap_uom
        if set_production_stage:
            row.production_stage_id = getattr(
                self._stage_row(
                    tenant_id=tenant_id,
                    stage_id=production_stage_id,
                    allow_inactive_id=row.production_stage_id,
                ),
                "id",
                None,
            )
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"bin_id": str(bin_id), "code": code})
        return self._bin_out(row)

    def _validate_hopper_capacity(
        self,
        *,
        tenant_id: UUID,
        storage_kind: str,
        capacity_quantity: Decimal | None,
        capacity_uom: str | None,
    ) -> None:
        if storage_kind != BIN_STORAGE_HOPPER:
            return
        assert_hopper_capacity_valid(
            storage_kind=storage_kind,
            capacity_quantity=capacity_quantity,
            capacity_uom=capacity_uom,
            capacity_uom_type_code=self._uom_type_code(tenant_id=tenant_id, code=capacity_uom),
        )

    def _validated_site_mode_change(self, *, tenant_id: UUID, site_id: UUID, feed_storage_mode: str) -> str:
        mode = normalize_feed_storage_mode(feed_storage_mode, allow_none=False)
        assert mode is not None
        inherited_bin_kinds = self._session.scalars(
            select(Bin.storage_kind)
            .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
            .join(Barn, (Barn.tenant_id == Pen.tenant_id) & (Barn.id == Pen.barn_id))
            .where(
                Bin.tenant_id == tenant_id,
                Barn.site_id == site_id,
                Barn.feed_storage_mode.is_(None),
                Bin.is_active.is_(True),
                Pen.is_active.is_(True),
                Barn.is_active.is_(True),
            )
        ).all()
        assert_mode_allows_active_bin_kinds(effective_mode=mode, active_bin_kinds=inherited_bin_kinds)
        return mode

    def _validated_barn_mode_change(
        self,
        *,
        tenant_id: UUID,
        barn: Barn,
        feed_storage_mode: str | None,
    ) -> str | None:
        new_own_mode = normalize_feed_storage_mode(feed_storage_mode, allow_none=True)
        site = self._require_site(tenant_id=tenant_id, site_id=barn.site_id)
        effective_mode, _ = resolve_effective_storage_mode(
            site_mode=site.feed_storage_mode,
            barn_mode=new_own_mode,
        )
        active_bin_kinds = self._session.scalars(
            select(Bin.storage_kind)
            .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
            .where(
                Bin.tenant_id == tenant_id,
                Pen.barn_id == barn.id,
                Bin.is_active.is_(True),
                Pen.is_active.is_(True),
            )
        ).all()
        assert_mode_allows_active_bin_kinds(effective_mode=effective_mode, active_bin_kinds=active_bin_kinds)
        return new_own_mode

    def _assert_hopper_unit_mutable(
        self,
        *,
        tenant_id: UUID,
        row: Bin,
        new_kind: str,
        cap_uom: str | None,
    ) -> None:
        if row.storage_kind != BIN_STORAGE_HOPPER:
            return
        if new_kind == BIN_STORAGE_HOPPER and (cap_uom or "") == (row.capacity_uom or ""):
            return
        has_txns = self._session.scalar(
            select(InputTransaction.id)
            .where(InputTransaction.tenant_id == tenant_id, InputTransaction.bin_id == row.id)
            .limit(1)
        )
        if has_txns is not None:
            raise HopperUnitImmutableError(
                details={"bin_id": str(row.id), "capacity_uom": row.capacity_uom},
            )

    def _restore_default_storage(self, *, tenant_id: UUID, barn_id: UUID) -> None:
        """Reactivate or create the barn's auto-managed ``_DEFAULT`` pen + bin."""
        pens = list(
            self._session.execute(
                select(Pen).where(
                    Pen.tenant_id == tenant_id,
                    Pen.barn_id == barn_id,
                    Pen.code == DEFAULT_PEN_CODE,
                )
            ).scalars()
        )
        if not pens:
            barn = self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
            pen_row = Pen(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                barn_id=barn_id,
                code=DEFAULT_PEN_CODE,
                name=barn.name,
                is_active=True,
            )
            self._session.add(pen_row)
            self._session.flush()
            bin_row = Bin(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                pen_id=pen_row.id,
                code=DEFAULT_BIN_CODE,
                name=barn.name,
                is_active=True,
            )
            self._session.add(bin_row)
            self._session.flush()
            return
        for pen in pens:
            _mark_active(pen)
            self._restore_default_bins(tenant_id=tenant_id, pen_id=pen.id)

    def _restore_default_bins(self, *, tenant_id: UUID, pen_id: UUID) -> None:
        bins = list(
            self._session.execute(
                select(Bin).where(
                    Bin.tenant_id == tenant_id,
                    Bin.pen_id == pen_id,
                    Bin.code == DEFAULT_BIN_CODE,
                )
            ).scalars()
        )
        if not bins:
            pen = self._require_pen(tenant_id=tenant_id, pen_id=pen_id)
            bin_row = Bin(
                tenant_id=tenant_id,
                id=uuid.uuid4(),
                pen_id=pen_id,
                code=DEFAULT_BIN_CODE,
                name=pen.name,
                is_active=True,
            )
            self._session.add(bin_row)
            self._session.flush()
            return
        for bin_row in bins:
            _mark_active(bin_row)

    def _deactivate_barn_tree(self, *, tenant_id: UUID, barn: Barn) -> None:
        _mark_deleted(barn)
        pens = list(
            self._session.execute(select(Pen).where(Pen.tenant_id == tenant_id, Pen.barn_id == barn.id)).scalars()
        )
        for pen in pens:
            self._deactivate_pen_tree(tenant_id=tenant_id, pen=pen)

    def _deactivate_pen_tree(self, *, tenant_id: UUID, pen: Pen) -> None:
        _mark_deleted(pen)
        bins = list(
            self._session.execute(select(Bin).where(Bin.tenant_id == tenant_id, Bin.pen_id == pen.id)).scalars()
        )
        for bin_row in bins:
            _mark_deleted(bin_row)

    def _require_site(self, *, tenant_id: UUID, site_id: UUID) -> Site:
        row = self._session.get(Site, (tenant_id, site_id))
        if row is None:
            raise LocationNotFoundError(details={"site_id": str(site_id)})
        return row

    def _require_barn(self, *, tenant_id: UUID, barn_id: UUID) -> Barn:
        row = self._session.get(Barn, (tenant_id, barn_id))
        if row is None:
            raise LocationNotFoundError(details={"barn_id": str(barn_id)})
        return row

    def _require_pen(self, *, tenant_id: UUID, pen_id: UUID) -> Pen:
        row = self._session.get(Pen, (tenant_id, pen_id))
        if row is None:
            raise LocationNotFoundError(details={"pen_id": str(pen_id)})
        return row

    def _require_bin(self, *, tenant_id: UUID, bin_id: UUID) -> Bin:
        row = self._session.get(Bin, (tenant_id, bin_id))
        if row is None:
            raise LocationNotFoundError(details={"bin_id": str(bin_id)})
        return row
