"""Canonical role codes used by site-scoped authorization (FR-1.4 / NFR-4.3)."""

from __future__ import annotations

# Approver actor: replenishment and inventory-adjustment approval within a site.
ROLE_APPROVER = "approver"

# Inventory manager actor: catalog/purchasing/dispatch + ledger writes within a site.
ROLE_DISPATCH = "inventory_manager"

# Alias: ledger mutators (consume, transfer, count adjust) use dispatch scope.
ROLE_LEDGER_WRITER = ROLE_DISPATCH

# Veterinarian / compliance actor: issue, amend, and revoke VFDs within a site.
ROLE_VETERINARIAN = "veterinarian"

# Codes that may be assigned via site-role grants (no arbitrary role inserts).
KNOWN_ROLE_CODES: frozenset[str] = frozenset(
    {ROLE_APPROVER, ROLE_DISPATCH, ROLE_VETERINARIAN},
)
