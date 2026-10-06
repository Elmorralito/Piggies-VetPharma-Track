"""SQLAlchemy adapter: minimum setup when a tenant is created."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.tenant_bootstrap import TenantBootstrapResult
from piggies_vetpharma_track.domain.identity.permissions import BUILTIN_ROLE_PERMISSIONS
from piggies_vetpharma_track.domain.identity.roles import KNOWN_ROLE_CODES, ROLE_DISPLAY_NAMES
from piggies_vetpharma_track.infrastructure.persistence.models.identity import Role, RolePermission
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)


class SqlAlchemyTenantBootstrapRepository:
    """Provision known roles and standard UoM catalog for a tenant."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._uom = SqlAlchemyUomCatalogRepository(session)

    def ensure_minimum_setup(self, *, tenant_id: UUID) -> TenantBootstrapResult:
        """Idempotently seed roles + UoM defaults required for catalog and grants."""
        created: list[str] = []
        existing = {
            row.code for row in self._session.execute(select(Role).where(Role.tenant_id == tenant_id)).scalars()
        }
        for code in sorted(KNOWN_ROLE_CODES):
            if code in existing:
                continue
            role_id = uuid.uuid4()
            self._session.add(
                Role(
                    tenant_id=tenant_id,
                    id=role_id,
                    code=code,
                    name=ROLE_DISPLAY_NAMES.get(code, code),
                    is_system=True,
                )
            )
            for permission in sorted(BUILTIN_ROLE_PERMISSIONS.get(code, ())):
                self._session.add(
                    RolePermission(
                        tenant_id=tenant_id,
                        role_id=role_id,
                        permission_code=permission,
                    )
                )
            created.append(code)
        if created:
            self._session.flush()

        before_types = len(self._uom.list_types(tenant_id=tenant_id, include_inactive=True))
        before_units = len(self._uom.list_units(tenant_id=tenant_id, include_inactive=True))
        self._uom.seed_defaults(tenant_id=tenant_id)
        after_types = len(self._uom.list_types(tenant_id=tenant_id, include_inactive=True))
        after_units = len(self._uom.list_units(tenant_id=tenant_id, include_inactive=True))

        return TenantBootstrapResult(
            tenant_id=tenant_id,
            roles_created=tuple(created),
            uom_types_ensured=max(0, after_types - before_types),
            uom_units_ensured=max(0, after_units - before_units),
        )
