"""Create a tenant role from the permission catalog."""

from __future__ import annotations

import re
from dataclasses import dataclass

from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import assert_is_tenant_admin
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import PERMISSION_CODES
from piggies_vetpharma_track.domain.identity.roles import KNOWN_ROLE_CODES

_CODE = re.compile(r"^[a-z][a-z0-9_]{1,62}$")


@dataclass(frozen=True, slots=True)
class RoleDefinition:
    """A role and the permissions it bundles."""

    code: str
    name: str
    is_system: bool
    permissions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CreateCustomRoleCommand:
    """Name, code, and catalog permissions for a new role."""

    code: str
    name: str
    permissions: tuple[str, ...]


class ManageCustomRolesHandler:
    """List roles and create custom ones. Creation is tenant_admin only."""

    def __init__(self, *, grants: SiteRoleGrantRepository) -> None:
        self._grants = grants

    def list_roles(self, context: AuthContext) -> tuple[RoleDefinition, ...]:
        """Every role in the tenant, with effective permissions."""
        from piggies_vetpharma_track.domain.identity.permissions import permissions_for_role

        stored = self._grants.stored_permissions(tenant_id=context.tenant_id)
        rows = self._grants.list_role_definitions(tenant_id=context.tenant_id)
        return tuple(
            RoleDefinition(
                code=code,
                name=name,
                is_system=is_system,
                permissions=tuple(sorted(permissions_for_role(code, stored))),
            )
            for code, name, is_system, _stored in rows
        )

    def create(self, context: AuthContext, command: CreateCustomRoleCommand) -> RoleDefinition:
        """Insert a non-system role. Built-in codes cannot be reused."""
        caller = self._grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        assert_is_tenant_admin(caller)
        code = command.code.strip()
        name = command.name.strip()
        if not _CODE.fullmatch(code) or code in KNOWN_ROLE_CODES:
            raise AuthorizationError(
                message="Role code must be a new lowercase identifier",
                details={"role_code": code},
            )
        if not name or len(name) > 255:
            raise AuthorizationError(message="Role name is required", details={"role_code": code})
        permissions = frozenset(command.permissions)
        unknown = permissions - PERMISSION_CODES
        if not permissions or unknown:
            raise AuthorizationError(
                message="Choose at least one catalog permission",
                details={"unknown": sorted(unknown)},
            )
        existing = {row[0] for row in self._grants.list_role_definitions(tenant_id=context.tenant_id)}
        if code in existing:
            raise AuthorizationError(
                message="A role with this code already exists",
                details={"role_code": code},
            )
        self._grants.create_role(
            tenant_id=context.tenant_id,
            code=code,
            name=name,
            permissions=permissions,
        )
        return RoleDefinition(
            code=code,
            name=name,
            is_system=False,
            permissions=tuple(sorted(permissions)),
        )
