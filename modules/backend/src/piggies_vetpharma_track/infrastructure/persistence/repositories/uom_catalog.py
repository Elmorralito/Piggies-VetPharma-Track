"""SQLAlchemy adapter for tenant UoM catalog."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.uom_catalog import (
    CreateUomTypeRequest,
    CreateUomUnitRequest,
    UomTypeRecord,
    UomUnitRecord,
)
from piggies_vetpharma_track.domain.catalog.errors import (
    DuplicateUomCodeError,
    UomTypeNotFoundError,
    UomUnknownError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import UomType, UomUnit

_DEFAULTS: tuple[tuple[str, str, tuple[tuple[str, str], ...]], ...] = (
    ("mass", "Mass", (("kg", "Kilogram"), ("g", "Gram"), ("mg", "Milligram"))),
    ("volume", "Volume", (("L", "Liter"), ("ml", "Milliliter"))),
    ("count", "Count", (("ea", "Each"),)),
    ("dose", "Dose", (("dose", "Dose"), ("doses", "Doses"))),
)


def _type_record(row: UomType) -> UomTypeRecord:
    return UomTypeRecord(id=row.id, code=row.code, name=row.name, is_active=row.is_active)


def _unit_record(row: UomUnit, *, type_code: str) -> UomUnitRecord:
    return UomUnitRecord(
        id=row.id,
        type_id=row.type_id,
        code=row.code,
        name=row.name,
        is_active=row.is_active,
        type_code=type_code,
    )


class SqlAlchemyUomCatalogRepository:
    """Persist and query tenant UoM types/units."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_types(self, *, tenant_id: UUID, include_inactive: bool = False) -> tuple[UomTypeRecord, ...]:
        """function list_types."""
        stmt = select(UomType).where(UomType.tenant_id == tenant_id).order_by(UomType.code)
        if not include_inactive:
            stmt = stmt.where(UomType.is_active.is_(True))
        return tuple(_type_record(row) for row in self._session.execute(stmt).scalars().all())

    def list_units(
        self,
        *,
        tenant_id: UUID,
        type_id: UUID | None = None,
        include_inactive: bool = False,
    ) -> tuple[UomUnitRecord, ...]:
        """function list_units."""
        stmt = (
            select(UomUnit, UomType.code)
            .join(
                UomType,
                (UomType.tenant_id == UomUnit.tenant_id) & (UomType.id == UomUnit.type_id),
            )
            .where(UomUnit.tenant_id == tenant_id)
            .order_by(UomType.code, UomUnit.code)
        )
        if type_id is not None:
            stmt = stmt.where(UomUnit.type_id == type_id)
        if not include_inactive:
            stmt = stmt.where(UomUnit.is_active.is_(True), UomType.is_active.is_(True))
        rows = self._session.execute(stmt).all()
        return tuple(_unit_record(unit, type_code=type_code) for unit, type_code in rows)

    def get_unit_by_code(self, *, tenant_id: UUID, code: str) -> UomUnitRecord | None:
        """function get_unit_by_code."""
        normalized = code.strip()
        if not normalized:
            return None
        row = self._session.execute(
            select(UomUnit, UomType.code)
            .join(
                UomType,
                (UomType.tenant_id == UomUnit.tenant_id) & (UomType.id == UomUnit.type_id),
            )
            .where(UomUnit.tenant_id == tenant_id, UomUnit.code == normalized)
        ).one_or_none()
        if row is None:
            return None
        unit, type_code = row
        return _unit_record(unit, type_code=type_code)

    def create_type(self, *, tenant_id: UUID, request: CreateUomTypeRequest) -> UomTypeRecord:
        """function create_type."""
        row = UomType(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=request.code.strip(),
            name=request.name.strip(),
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateUomCodeError(details={"code": request.code}) from exc
        return _type_record(row)

    def create_unit(self, *, tenant_id: UUID, request: CreateUomUnitRequest) -> UomUnitRecord:
        """function create_unit."""
        type_row = self._session.get(UomType, (tenant_id, request.type_id))
        if type_row is None:
            raise UomTypeNotFoundError()
        row = UomUnit(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            type_id=request.type_id,
            code=request.code.strip(),
            name=request.name.strip(),
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateUomCodeError(details={"code": request.code}) from exc
        return _unit_record(row, type_code=type_row.code)

    def set_type_active(self, *, tenant_id: UUID, type_id: UUID, is_active: bool) -> UomTypeRecord:
        """function set_type_active."""
        row = self._session.get(UomType, (tenant_id, type_id))
        if row is None:
            raise UomTypeNotFoundError()
        row.is_active = is_active
        self._session.flush()
        return _type_record(row)

    def set_unit_active(self, *, tenant_id: UUID, unit_id: UUID, is_active: bool) -> UomUnitRecord:
        """function set_unit_active."""
        row = self._session.get(UomUnit, (tenant_id, unit_id))
        if row is None:
            raise UomUnknownError(details={"unit_id": str(unit_id)})
        type_row = self._session.get(UomType, (tenant_id, row.type_id))
        type_code = type_row.code if type_row is not None else ""
        row.is_active = is_active
        self._session.flush()
        return _unit_record(row, type_code=type_code)

    def seed_defaults(self, *, tenant_id: UUID) -> tuple[UomTypeRecord, ...]:
        """function seed_defaults."""
        for type_code, type_name, units in _DEFAULTS:
            existing = self._session.execute(
                select(UomType).where(UomType.tenant_id == tenant_id, UomType.code == type_code)
            ).scalar_one_or_none()
            if existing is None:
                nested = self._session.begin_nested()
                try:
                    existing = UomType(
                        tenant_id=tenant_id,
                        id=uuid.uuid4(),
                        code=type_code,
                        name=type_name,
                        is_active=True,
                    )
                    self._session.add(existing)
                    self._session.flush()
                    nested.commit()
                except IntegrityError:
                    nested.rollback()
                    existing = self._session.execute(
                        select(UomType).where(
                            UomType.tenant_id == tenant_id,
                            UomType.code == type_code,
                        )
                    ).scalar_one()
            for unit_code, unit_name in units:
                unit = self._session.execute(
                    select(UomUnit).where(
                        UomUnit.tenant_id == tenant_id,
                        UomUnit.code == unit_code,
                    )
                ).scalar_one_or_none()
                if unit is None:
                    nested = self._session.begin_nested()
                    try:
                        self._session.add(
                            UomUnit(
                                tenant_id=tenant_id,
                                id=uuid.uuid4(),
                                type_id=existing.id,
                                code=unit_code,
                                name=unit_name,
                                is_active=True,
                            )
                        )
                        self._session.flush()
                        nested.commit()
                    except IntegrityError:
                        nested.rollback()
        self._session.flush()
        return self.list_types(tenant_id=tenant_id, include_inactive=True)
