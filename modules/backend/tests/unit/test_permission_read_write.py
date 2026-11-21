"""Module read/write permission aliases and expansion."""

from __future__ import annotations

from piggies_vetpharma_track.domain.identity.permissions import (
    CATALOG_MANAGE,
    CATALOG_READ,
    CATALOG_WRITE,
    LOCATIONS_MANAGE,
    LOCATIONS_READ,
    LOCATIONS_WRITE,
    RECEIPTS_INTAKE,
    RECEIPTS_READ,
    RECEIPTS_WRITE,
    expand_permissions,
    permission_satisfied,
    permissions_for_role,
)
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH


def test_module_rw_aliases_and_expansion() -> None:
    # write / legacy → read+write; bare read does not write
    assert permission_satisfied(frozenset({LOCATIONS_WRITE}), LOCATIONS_READ)
    assert not permission_satisfied(frozenset({LOCATIONS_READ}), LOCATIONS_WRITE)
    assert permission_satisfied(frozenset({CATALOG_MANAGE}), CATALOG_READ)
    assert permission_satisfied(frozenset({CATALOG_MANAGE}), CATALOG_WRITE)
    expanded = expand_permissions(frozenset({LOCATIONS_MANAGE}))
    assert {LOCATIONS_READ, LOCATIONS_WRITE, LOCATIONS_MANAGE} <= expanded

    # receipts: intake aliases write; read alone is not enough to write
    assert permission_satisfied(frozenset({RECEIPTS_INTAKE}), RECEIPTS_READ)
    assert permission_satisfied(frozenset({RECEIPTS_INTAKE}), RECEIPTS_WRITE)
    assert not permission_satisfied(frozenset({RECEIPTS_READ}), RECEIPTS_WRITE)
    assert {RECEIPTS_READ, RECEIPTS_WRITE} <= expand_permissions(frozenset({RECEIPTS_INTAKE}))

    held = permissions_for_role(ROLE_DISPATCH)
    assert LOCATIONS_READ in held and LOCATIONS_WRITE in held
