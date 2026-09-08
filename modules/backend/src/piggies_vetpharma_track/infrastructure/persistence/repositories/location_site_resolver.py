"""Resolve barn/pen/bin nodes to their owning site within a tenant."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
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
