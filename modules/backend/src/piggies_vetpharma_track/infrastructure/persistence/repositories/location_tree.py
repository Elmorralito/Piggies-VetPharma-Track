"""SQLAlchemy adapter: location hierarchy tree reads and writes (FR-1.3)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from decimal import Decimal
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
)
from piggies_vetpharma_track.domain.location.errors import (
    DuplicateLocationCodeError,
    LocationNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site


def _site_node(row: Site, *, barns: tuple[BarnNode, ...] = ()) -> SiteNode:
    return SiteNode(
        id=row.id,
        code=row.code,
        name=row.name,
        timezone=row.timezone,
        is_active=row.is_active,
        barns=barns,
    )


def _barn_node(row: Barn, *, pens: tuple[PenNode, ...] = ()) -> BarnNode:
    return BarnNode(
        id=row.id,
        code=row.code,
        name=row.name,
        is_active=row.is_active,
        pens=pens,
    )


def _pen_node(row: Pen, *, bins: tuple[BinNode, ...] = ()) -> PenNode:
    return PenNode(
        id=row.id,
        code=row.code,
        name=row.name,
        is_active=row.is_active,
        bins=bins,
    )


def _bin_node(row: Bin) -> BinNode:
    return BinNode(
        id=row.id,
        code=row.code,
        name=row.name,
        capacity_quantity=row.capacity_quantity,
        capacity_uom=row.capacity_uom,
        is_active=row.is_active,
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

        bins_by_pen: dict[UUID, list[BinNode]] = defaultdict(list)
        for row in bins:
            bins_by_pen[row.pen_id].append(_bin_node(row))

        pens_by_barn: dict[UUID, list[PenNode]] = defaultdict(list)
        for pen in pens:
            pens_by_barn[pen.barn_id].append(
                _pen_node(pen, bins=tuple(bins_by_pen.get(pen.id, ()))),
            )

        barns_by_site: dict[UUID, list[BarnNode]] = defaultdict(list)
        for barn in barns:
            barns_by_site[barn.site_id].append(
                _barn_node(barn, pens=tuple(pens_by_barn.get(barn.id, ()))),
            )

        return LocationTreeResult(
            sites=tuple(_site_node(site, barns=tuple(barns_by_site.get(site.id, ()))) for site in sites),
        )


class SqlAlchemyLocationWriter:
    """Create and soft-deactivate site → barn → pen → bin nodes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_site(
        self,
        *,
        tenant_id: UUID,
        code: str,
        name: str,
        timezone: str = "UTC",
    ) -> SiteNode:
        """function create_site."""
        row = Site(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=code,
            name=name,
            timezone=timezone,
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"code": code})
        return _site_node(row)

    def create_barn(
        self,
        *,
        tenant_id: UUID,
        site_id: UUID,
        code: str,
        name: str,
    ) -> BarnNode:
        """function create_barn."""
        self._require_site(tenant_id=tenant_id, site_id=site_id)
        row = Barn(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            site_id=site_id,
            code=code,
            name=name,
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"site_id": str(site_id), "code": code})
        return _barn_node(row)

    def create_pen(
        self,
        *,
        tenant_id: UUID,
        barn_id: UUID,
        code: str,
        name: str,
    ) -> PenNode:
        """function create_pen."""
        self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
        row = Pen(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            barn_id=barn_id,
            code=code,
            name=name,
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"barn_id": str(barn_id), "code": code})
        return _pen_node(row)

    def create_bin(
        self,
        *,
        tenant_id: UUID,
        pen_id: UUID,
        code: str,
        name: str,
        capacity_quantity: Decimal | None = None,
        capacity_uom: str | None = None,
    ) -> BinNode:
        """function create_bin."""
        self._require_pen(tenant_id=tenant_id, pen_id=pen_id)
        row = Bin(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            pen_id=pen_id,
            code=code,
            name=name,
            capacity_quantity=capacity_quantity,
            capacity_uom=capacity_uom,
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            _map_integrity(exc, details={"pen_id": str(pen_id), "code": code})
        return _bin_node(row)

    def deactivate_site(self, *, tenant_id: UUID, site_id: UUID) -> SiteNode:
        """function deactivate_site."""
        row = self._require_site(tenant_id=tenant_id, site_id=site_id)
        row.is_active = False
        self._session.flush()
        return _site_node(row)

    def deactivate_barn(self, *, tenant_id: UUID, barn_id: UUID) -> BarnNode:
        """function deactivate_barn."""
        row = self._require_barn(tenant_id=tenant_id, barn_id=barn_id)
        row.is_active = False
        self._session.flush()
        return _barn_node(row)

    def deactivate_pen(self, *, tenant_id: UUID, pen_id: UUID) -> PenNode:
        """function deactivate_pen."""
        row = self._require_pen(tenant_id=tenant_id, pen_id=pen_id)
        row.is_active = False
        self._session.flush()
        return _pen_node(row)

    def deactivate_bin(self, *, tenant_id: UUID, bin_id: UUID) -> BinNode:
        """function deactivate_bin."""
        row = self._require_bin(tenant_id=tenant_id, bin_id=bin_id)
        row.is_active = False
        self._session.flush()
        return _bin_node(row)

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
