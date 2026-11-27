"""Resolve barn/pen/bin nodes to their owning site within a tenant."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.location_site_resolver import (
    BinStorageInfo,
    LocationScopeRef,
)
from piggies_vetpharma_track.domain.identity.errors import LocationScopeError
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site


class SqlAlchemyLocationSiteResolver:
    """SQLAlchemy adapter for FR-1.4 location → site resolution."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def resolve_site_id(self, *, tenant_id: UUID, location: LocationScopeRef) -> UUID:
        """Return the site that owns the referenced location node."""
        if location.populated_count() != 1:
            raise LocationScopeError(
                message="Provide exactly one of site_id, barn_id, pen_id, or bin_id",
                details={"populated": location.populated_count()},
            )

        if location.site_id is not None:
            site = self._session.get(Site, (tenant_id, location.site_id))
            if site is None:
                raise LocationScopeError(
                    message="Site not found in tenant",
                    details={"site_id": str(location.site_id)},
                )
            return site.id

        if location.barn_id is not None:
            barn = self._session.get(Barn, (tenant_id, location.barn_id))
            if barn is None:
                raise LocationScopeError(
                    message="Barn not found in tenant",
                    details={"barn_id": str(location.barn_id)},
                )
            return barn.site_id

        if location.pen_id is not None:
            statement = (
                select(Barn.site_id)
                .join(Pen, (Pen.tenant_id == Barn.tenant_id) & (Pen.barn_id == Barn.id))
                .where(Pen.tenant_id == tenant_id, Pen.id == location.pen_id)
            )
            site_id = self._session.execute(statement).scalar_one_or_none()
            if site_id is None:
                raise LocationScopeError(
                    message="Pen not found in tenant",
                    details={"pen_id": str(location.pen_id)},
                )
            return site_id

        statement = (
            select(Barn.site_id)
            .join(Pen, (Pen.tenant_id == Barn.tenant_id) & (Pen.barn_id == Barn.id))
            .join(Bin, (Bin.tenant_id == Pen.tenant_id) & (Bin.pen_id == Pen.id))
            .where(Bin.tenant_id == tenant_id, Bin.id == location.bin_id)
        )
        site_id = self._session.execute(statement).scalar_one_or_none()
        if site_id is None:
            raise LocationScopeError(
                message="Bin not found in tenant",
                details={"bin_id": str(location.bin_id)},
            )
        return site_id

    def resolve_bin_storage(self, *, tenant_id: UUID, bin_id: UUID) -> BinStorageInfo | None:
        """Return storage_kind + fixed capacity_uom for a bin."""
        row = self._session.execute(
            select(Bin.id, Barn.site_id, Bin.storage_kind, Bin.capacity_uom)
            .select_from(Bin)
            .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
            .join(Barn, (Barn.tenant_id == Pen.tenant_id) & (Barn.id == Pen.barn_id))
            .where(Bin.tenant_id == tenant_id, Bin.id == bin_id)
        ).one_or_none()
        if row is None:
            return None
        return BinStorageInfo(
            bin_id=row.id,
            site_id=row.site_id,
            storage_kind=row.storage_kind,
            capacity_uom=row.capacity_uom,
        )

    def resolve_bin_sites(self, *, tenant_id: UUID, bin_ids: Iterable[UUID]) -> dict[UUID, UUID]:
        """Batch-map bin IDs to their owning site IDs within ``tenant_id``."""
        unique = tuple(dict.fromkeys(bin_ids))
        if not unique:
            return {}
        rows = self._session.execute(
            select(Bin.id, Barn.site_id)
            .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
            .join(Barn, (Barn.tenant_id == Pen.tenant_id) & (Barn.id == Pen.barn_id))
            .where(Bin.tenant_id == tenant_id, Bin.id.in_(unique))
        ).all()
        return {row.id: row.site_id for row in rows}


def bins_in_sites_subquery(*, tenant_id: UUID, site_ids: Collection[UUID]) -> Select[UUID]:
    """Select bin IDs owned by any of ``site_ids`` within ``tenant_id``."""
    return (
        select(Bin.id)
        .join(Pen, (Pen.tenant_id == Bin.tenant_id) & (Pen.id == Bin.pen_id))
        .join(Barn, (Barn.tenant_id == Pen.tenant_id) & (Barn.id == Pen.barn_id))
        .where(Bin.tenant_id == tenant_id, Barn.site_id.in_(tuple(dict.fromkeys(site_ids))))
    )
