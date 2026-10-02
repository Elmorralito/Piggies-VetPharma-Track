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

# Tenant administrator: tenant-wide console + ACL management.
# Stored as a user_role row (site_id is an assignment anchor only); authorization
# treats any tenant_admin grant as tenant-wide, not site-scoped.
ROLE_TENANT_ADMIN = "tenant_admin"

# Site-scoped operational roles (authorization requires matching site_id).
SITE_SCOPED_ROLE_CODES: frozenset[str] = frozenset(
    {ROLE_APPROVER, ROLE_DISPATCH, ROLE_VETERINARIAN},
)

# Codes that may be assigned via site-role grants (no arbitrary role inserts).
KNOWN_ROLE_CODES: frozenset[str] = frozenset(
    {*SITE_SCOPED_ROLE_CODES, ROLE_TENANT_ADMIN},
)

# Display names for minimum tenant bootstrap (roles must exist before grants).
ROLE_DISPLAY_NAMES: dict[str, str] = {
    ROLE_TENANT_ADMIN: "Tenant administrator",
    ROLE_DISPATCH: "Inventory manager",
    ROLE_APPROVER: "Approver",
    ROLE_VETERINARIAN: "Veterinarian",
}
