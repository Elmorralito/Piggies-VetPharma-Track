"""SQLAlchemy adapter for tenant UoM catalog."""

from __future__ import annotations

import uuid
from decimal import Decimal
from uuid import UUID

from sqlalchemy import or_, select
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
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import UomConversion, UomType, UomUnit

# code, English name, Spanish name, units (code, en, es)
_DEFAULTS: tuple[tuple[str, str, str, tuple[tuple[str, str, str], ...]], ...] = (
    (
        "mass",
        "Mass",
        "Masa",
        (
            ("kg", "Kilogram", "Kilogramo"),
            ("g", "Gram", "Gramo"),
            ("mg", "Milligram", "Miligramo"),
            ("ton", "Metric Ton", "Tonelada"),
            ("lb", "Pound", "Libra"),
        ),
    ),
    (
        "volume",
        "Volume",
        "Volumen",
        (
            ("L", "Liter", "Litro"),
            ("ml", "Milliliter", "Mililitro"),
            ("m3", "Cubic Meter", "Metro cúbico"),
        ),
    ),
    ("count", "Count", "Conteo", (("ea", "Each", "Unidad"),)),
    ("packaging", "Packaging", "Empaque", (("sack", "Sack / Bag", "Bulto / Saco"),)),
    ("dose", "Dose", "Dosis", (("dose", "Dose", "Dosis"), ("doses", "Doses", "Dosis"))),
)


def _type_record(row: UomType) -> UomTypeRecord:
    return UomTypeRecord(
        id=row.id,
        code=row.code,
        name=row.name,
        name_es=row.name_es,
        is_active=row.is_active,
    )


def _unit_record(row: UomUnit, *, type_code: str) -> UomUnitRecord:
    return UomUnitRecord(
        id=row.id,
        type_id=row.type_id,
        code=row.code,
        name=row.name,
        name_es=row.name_es,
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
            name_es=request.name_es,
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
            name_es=request.name_es,
            is_active=True,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateUomCodeError(details={"code": request.code}) from exc
        return _unit_record(row, type_code=type_row.code)

    def update_type(
        self,
        *,
        tenant_id: UUID,
        type_id: UUID,
        is_active: bool | None = None,
        name: str | None = None,
        name_es: str | None = None,
        set_name_es: bool = False,
    ) -> UomTypeRecord:
        """function update_type."""
        row = self._session.get(UomType, (tenant_id, type_id))
        if row is None:
            raise UomTypeNotFoundError()
        if is_active is not None:
            row.is_active = is_active
        if name is not None:
            row.name = name
        if set_name_es:
            row.name_es = name_es
        self._session.flush()
        return _type_record(row)

    def update_unit(
        self,
        *,
        tenant_id: UUID,
        unit_id: UUID,
        is_active: bool | None = None,
        name: str | None = None,
        name_es: str | None = None,
        set_name_es: bool = False,
    ) -> UomUnitRecord:
        """function update_unit."""
        row = self._session.get(UomUnit, (tenant_id, unit_id))
        if row is None:
            raise UomUnknownError(details={"unit_id": str(unit_id)})
        type_row = self._session.get(UomType, (tenant_id, row.type_id))
        type_code = type_row.code if type_row is not None else ""
        if is_active is not None:
            row.is_active = is_active
        if name is not None:
            row.name = name
        if set_name_es:
            row.name_es = name_es
        self._session.flush()
        return _unit_record(row, type_code=type_code)

    def seed_defaults(self, *, tenant_id: UUID) -> tuple[UomTypeRecord, ...]:
        """Idempotently ensure built-in types/units, including Spanish labels."""
        for type_code, type_name, type_name_es, units in _DEFAULTS:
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
                        name_es=type_name_es,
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
            elif existing.name_es is None:
                existing.name_es = type_name_es
            for unit_code, unit_name, unit_name_es in units:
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
                                name_es=unit_name_es,
                                is_active=True,
                            )
                        )
                        self._session.flush()
                        nested.commit()
                    except IntegrityError:
                        nested.rollback()
                elif unit.name_es is None:
                    unit.name_es = unit_name_es
        self._session.flush()
        return self.list_types(tenant_id=tenant_id, include_inactive=True)

    def list_conversion_factors(
        self,
        *,
        tenant_id: UUID,
        item_id: UUID,
    ) -> dict[tuple[str, str], Decimal]:
        """Return directional (from_uom, to_uom) → factor map; item overrides win."""
        rows = (
            self._session.execute(
                select(UomConversion).where(
                    UomConversion.tenant_id == tenant_id,
                    or_(UomConversion.item_id.is_(None), UomConversion.item_id == item_id),
                )
            )
            .scalars()
            .all()
        )
        factors: dict[tuple[str, str], Decimal] = {}
        for row in rows:
            if row.item_id is None:
                factors[(row.from_uom, row.to_uom)] = Decimal(row.factor)
        for row in rows:
            if row.item_id is not None:
                factors[(row.from_uom, row.to_uom)] = Decimal(row.factor)
        return factors
