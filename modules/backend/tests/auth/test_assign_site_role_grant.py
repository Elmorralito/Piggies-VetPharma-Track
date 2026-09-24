"""Unit tests for AssignSiteRoleGrantHandler ACL rules."""

from __future__ import annotations

from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.use_cases.assign_site_role_grant import (
    AssignSiteRoleGrantCommand,
    AssignSiteRoleGrantHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_TENANT_ADMIN,
)


class _FakeGrants:
    def __init__(self, by_user: dict, *, has_admin: bool = False) -> None:
        self._by_user = by_user
        self._has_admin = has_admin
        self.assigned: list[tuple] = []

    def list_for_user(self, *, tenant_id, user_id):  # noqa: ANN001
        return self._by_user.get(user_id, ())

    def tenant_has_admin(self, *, tenant_id) -> bool:  # noqa: ANN001
        return self._has_admin

    def assign(self, *, tenant_id, user_id, role_code, site_id):  # noqa: ANN001
        grant = SiteRoleGrant(role_code=role_code, site_id=site_id)
        self.assigned.append((tenant_id, user_id, role_code, site_id))
        return grant


def _context(*, tenant_id, user_id) -> AuthContext:  # noqa: ANN001
    return AuthContext(
        tenant_id=tenant_id,
        user_id=user_id,
        email="caller@example.com",
        role_codes=(),
        site_role_grants=(),
    )


def test_inventory_manager_can_assign_site_scoped_role() -> None:
    tenant_id = uuid4()
    manager_id = uuid4()
    target_user = uuid4()
    site_id = uuid4()
    grants = _FakeGrants(
        {
            manager_id: (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=site_id),),
        },
    )
    handler = AssignSiteRoleGrantHandler(grants=grants, writer=grants)

    result = handler.handle(
        _context(tenant_id=tenant_id, user_id=manager_id),
        AssignSiteRoleGrantCommand(
            user_id=target_user,
            role_code=ROLE_APPROVER,
            site_id=site_id,
        ),
    )

    assert result.role_code == ROLE_APPROVER
    assert result.site_id == site_id


def test_inventory_manager_cannot_assign_tenant_admin_when_admin_exists() -> None:
    tenant_id = uuid4()
    manager_id = uuid4()
    site_id = uuid4()
    grants = _FakeGrants(
        {
            manager_id: (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=site_id),),
        },
        has_admin=True,
    )
    handler = AssignSiteRoleGrantHandler(grants=grants, writer=grants)

    with pytest.raises(AuthorizationError) as exc_info:
        handler.handle(
            _context(tenant_id=tenant_id, user_id=manager_id),
            AssignSiteRoleGrantCommand(
                user_id=uuid4(),
                role_code=ROLE_TENANT_ADMIN,
                site_id=site_id,
            ),
        )
    assert exc_info.value.error_code == "FORBIDDEN"


def test_inventory_manager_can_bootstrap_first_tenant_admin() -> None:
    tenant_id = uuid4()
    manager_id = uuid4()
    site_id = uuid4()
    grants = _FakeGrants(
        {
            manager_id: (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=site_id),),
        },
        has_admin=False,
    )
    handler = AssignSiteRoleGrantHandler(grants=grants, writer=grants)

    result = handler.handle(
        _context(tenant_id=tenant_id, user_id=manager_id),
        AssignSiteRoleGrantCommand(
            user_id=manager_id,
            role_code=ROLE_TENANT_ADMIN,
            site_id=site_id,
        ),
    )
    assert result.role_code == ROLE_TENANT_ADMIN


def test_tenant_admin_can_assign_tenant_admin_and_site_roles() -> None:
    tenant_id = uuid4()
    admin_id = uuid4()
    anchor_site = uuid4()
    other_site = uuid4()
    grants = _FakeGrants(
        {
            admin_id: (SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=anchor_site),),
        },
        has_admin=True,
    )
    handler = AssignSiteRoleGrantHandler(grants=grants, writer=grants)
    ctx = _context(tenant_id=tenant_id, user_id=admin_id)

    admin_grant = handler.handle(
        ctx,
        AssignSiteRoleGrantCommand(
            user_id=uuid4(),
            role_code=ROLE_TENANT_ADMIN,
            site_id=other_site,
        ),
    )
    site_grant = handler.handle(
        ctx,
        AssignSiteRoleGrantCommand(
            user_id=uuid4(),
            role_code=ROLE_APPROVER,
            site_id=other_site,
        ),
    )

    assert admin_grant.role_code == ROLE_TENANT_ADMIN
    assert site_grant.role_code == ROLE_APPROVER
