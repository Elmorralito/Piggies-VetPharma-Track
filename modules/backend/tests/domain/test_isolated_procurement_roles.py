"""Built-in procurement roles are independently assignable."""

from __future__ import annotations

from piggies_vetpharma_track.domain.identity.permissions import (
    PROCUREMENT_ORDERS,
    PROCUREMENT_RECEIVE,
    PROCUREMENT_REQUESTS,
    permissions_for_role,
)
from piggies_vetpharma_track.domain.identity.roles import (
    KNOWN_ROLE_CODES,
    ROLE_DISPATCH,
    ROLE_PROCUREMENT_ORDERS,
    ROLE_PROCUREMENT_RECEIVE,
    ROLE_PROCUREMENT_REQUESTS,
    SITE_SCOPED_ROLE_CODES,
)
from piggies_vetpharma_track.domain.search.kinds import KIND_PURCHASE_ORDER, KIND_PURCHASE_REQUEST
from piggies_vetpharma_track.domain.search.scope import KIND_ROLE_MATRIX


def test_isolated_procurement_roles_are_known_and_site_scoped() -> None:
    isolated = {
        ROLE_PROCUREMENT_REQUESTS,
        ROLE_PROCUREMENT_ORDERS,
        ROLE_PROCUREMENT_RECEIVE,
    }
    assert isolated <= SITE_SCOPED_ROLE_CODES
    assert isolated <= KNOWN_ROLE_CODES


def test_isolated_roles_carry_one_procurement_cap() -> None:
    assert permissions_for_role(ROLE_PROCUREMENT_REQUESTS) == frozenset({PROCUREMENT_REQUESTS})
    assert permissions_for_role(ROLE_PROCUREMENT_ORDERS) == frozenset({PROCUREMENT_ORDERS})
    assert permissions_for_role(ROLE_PROCUREMENT_RECEIVE) == frozenset({PROCUREMENT_RECEIVE})


def test_inventory_manager_still_bundles_all_three() -> None:
    bundled = permissions_for_role(ROLE_DISPATCH)
    assert {PROCUREMENT_REQUESTS, PROCUREMENT_ORDERS, PROCUREMENT_RECEIVE} <= bundled


def test_search_matrix_matches_isolated_caps() -> None:
    assert ROLE_PROCUREMENT_ORDERS in KIND_ROLE_MATRIX[KIND_PURCHASE_ORDER]
    assert ROLE_PROCUREMENT_RECEIVE in KIND_ROLE_MATRIX[KIND_PURCHASE_ORDER]
    assert ROLE_PROCUREMENT_REQUESTS not in KIND_ROLE_MATRIX[KIND_PURCHASE_ORDER]
    assert ROLE_PROCUREMENT_REQUESTS in KIND_ROLE_MATRIX[KIND_PURCHASE_REQUEST]
    assert ROLE_PROCUREMENT_ORDERS not in KIND_ROLE_MATRIX[KIND_PURCHASE_REQUEST]
