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

# Isolated procurement roles: one write capability each, assignable without
# inventory_manager. inventory_manager still bundles all three.
ROLE_PROCUREMENT_REQUESTS = "procurement_requests"
ROLE_PROCUREMENT_ORDERS = "procurement_orders"
ROLE_PROCUREMENT_RECEIVE = "procurement_receive"

# Director / management actor: read-only Insights (balance, purchasing, stock, waste).
# Assigned at a site like any other role; a tenant admin can additionally widen the
# user's Insights scope to the whole tenant or narrow it with scope rules.
ROLE_DIRECTOR = "director"

# Tenant administrator: tenant-wide console + ACL management.
# Stored as a user_role row (site_id is an assignment anchor only); authorization
# treats any tenant_admin grant as tenant-wide, not site-scoped.
ROLE_TENANT_ADMIN = "tenant_admin"

# Site-scoped operational roles (authorization requires matching site_id).
SITE_SCOPED_ROLE_CODES: frozenset[str] = frozenset(
    {
        ROLE_APPROVER,
        ROLE_DISPATCH,
        ROLE_VETERINARIAN,
        ROLE_PROCUREMENT_REQUESTS,
        ROLE_PROCUREMENT_ORDERS,
        ROLE_PROCUREMENT_RECEIVE,
        ROLE_DIRECTOR,
    },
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
    ROLE_PROCUREMENT_REQUESTS: "Purchase requests",
    ROLE_PROCUREMENT_ORDERS: "Purchase orders",
    ROLE_PROCUREMENT_RECEIVE: "Receive at site",
    ROLE_DIRECTOR: "Director",
}
