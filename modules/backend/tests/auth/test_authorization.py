"""Unit tests for farm/site-scoped role authorization (FR-1.4)."""

from __future__ import annotations

from uuid import uuid4

import pytest

from piggies_vetpharma_track.domain.identity.auth_context import SiteRoleGrant
from piggies_vetpharma_track.domain.identity.authorization import (
    assert_any_permission_at_any_site,
    assert_any_permission_at_site,
    assert_can_approve_at_site,
    assert_can_dispatch_at_site,
    assert_has_role_at_site,
    assert_is_tenant_admin,
    has_any_permission_at_any_site,
    has_role_at_site,
    has_tenant_admin,
)
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import PROCUREMENT_ORDERS, PROCUREMENT_RECEIVE
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DISPATCH,
    ROLE_TENANT_ADMIN,
)


def test_has_role_at_site_matches_exact_grant() -> None:
    site_a = uuid4()
    site_b = uuid4()
    grants = (
        SiteRoleGrant(role_code=ROLE_APPROVER, site_id=site_a),
        SiteRoleGrant(role_code="barn_staff", site_id=site_b),
    )

    assert has_role_at_site(grants, role_code=ROLE_APPROVER, site_id=site_a) is True
    assert has_role_at_site(grants, role_code=ROLE_APPROVER, site_id=site_b) is False
    assert has_role_at_site(grants, role_code="barn_staff", site_id=site_a) is False


def test_assert_has_role_at_site_raises_authorization_error() -> None:
    site_id = uuid4()
    grants = (SiteRoleGrant(role_code=ROLE_APPROVER, site_id=site_id),)
    other_site = uuid4()

    with pytest.raises(AuthorizationError) as exc_info:
        assert_has_role_at_site(grants, role_code=ROLE_APPROVER, site_id=other_site)

    assert exc_info.value.error_code == "FORBIDDEN"
    assert_has_role_at_site(grants, role_code=ROLE_APPROVER, site_id=site_id)


def test_approval_and_dispatch_use_canonical_role_codes() -> None:
    site_id = uuid4()
    grants = (
        SiteRoleGrant(role_code=ROLE_APPROVER, site_id=site_id),
        SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=site_id),
    )
    assert_can_approve_at_site(grants, site_id=site_id)
    assert_can_dispatch_at_site(grants, site_id=site_id)

    with pytest.raises(AuthorizationError):
        assert_can_approve_at_site(
            (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=site_id),),
            site_id=site_id,
        )


def test_tenant_admin_is_tenant_wide_not_site_scoped() -> None:
    site_a = uuid4()
    site_b = uuid4()
    grants = (SiteRoleGrant(role_code=ROLE_TENANT_ADMIN, site_id=site_a),)

    assert has_tenant_admin(grants) is True
    assert has_tenant_admin(()) is False
    # Capability ignores which site anchored the grant row.
    assert has_role_at_site(grants, role_code=ROLE_TENANT_ADMIN, site_id=site_b) is False
    assert_is_tenant_admin(grants)

    with pytest.raises(AuthorizationError) as exc_info:
        assert_is_tenant_admin((SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=site_a),))
    assert exc_info.value.error_code == "FORBIDDEN"


def test_any_permission_accepts_one_matching_catalog_code() -> None:
    site_id = uuid4()
    grants = (SiteRoleGrant(role_code=ROLE_DISPATCH, site_id=site_id),)
    assert has_any_permission_at_any_site(grants, permissions=(PROCUREMENT_RECEIVE, PROCUREMENT_ORDERS)) is True
    assert_any_permission_at_site(
        grants,
        permissions=(PROCUREMENT_RECEIVE, PROCUREMENT_ORDERS),
        site_id=site_id,
    )
    assert_any_permission_at_any_site(grants, permissions=(PROCUREMENT_ORDERS, PROCUREMENT_RECEIVE))

    with pytest.raises(AuthorizationError):
        assert_any_permission_at_any_site(
            (SiteRoleGrant(role_code=ROLE_APPROVER, site_id=site_id),),
            permissions=(PROCUREMENT_ORDERS, PROCUREMENT_RECEIVE),
        )
