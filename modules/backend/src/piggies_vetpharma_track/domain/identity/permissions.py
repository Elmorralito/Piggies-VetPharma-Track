"""Permission catalog. Roles bundle these; grants assign a role at a site.

Built-in role codes keep their historical capabilities here so existing grants
keep working. A custom role has no built-in set; its capabilities are the
``role_permission`` rows stored for that code.

Module capabilities are ``*.read`` / ``*.write``. Legacy single codes
(``*.manage``, ``stock.consume``, …) still validate and imply write (+ read).
"""

from __future__ import annotations

from collections.abc import Mapping

from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DIRECTOR,
    ROLE_DISPATCH,
    ROLE_PROCUREMENT_ORDERS,
    ROLE_PROCUREMENT_RECEIVE,
    ROLE_PROCUREMENT_REQUESTS,
    ROLE_VETERINARIAN,
)

# --- Module read/write (admin checklist) ------------------------------------

LOCATIONS_READ = "locations.read"
LOCATIONS_WRITE = "locations.write"
CATALOG_READ = "catalog.read"
CATALOG_WRITE = "catalog.write"
SUPPLIERS_READ = "suppliers.read"
SUPPLIERS_WRITE = "suppliers.write"
STOCK_READ = "stock.read"
STOCK_WRITE = "stock.write"
PROCUREMENT_REQUESTS_READ = "procurement.requests.read"
PROCUREMENT_REQUESTS_WRITE = "procurement.requests.write"
PROCUREMENT_ORDERS_READ = "procurement.orders.read"
PROCUREMENT_ORDERS_WRITE = "procurement.orders.write"
PROCUREMENT_RECEIVE_READ = "procurement.receive.read"
PROCUREMENT_RECEIVE_WRITE = "procurement.receive.write"
TRANSFERS_READ = "transfers.read"
TRANSFERS_WRITE = "transfers.write"
LEDGER_READ = "ledger.read"
LEDGER_WRITE = "ledger.write"
COUNTS_READ = "counts.read"
COUNTS_WRITE = "counts.write"
REPLENISHMENT_READ = "replenishment.read"
REPLENISHMENT_WRITE = "replenishment.write"
COMPLIANCE_READ = "compliance.read"
COMPLIANCE_WRITE = "compliance.write"
FEED_MILL_READ = "feed_mill.read"
FEED_MILL_WRITE = "feed_mill.write"
RECEIPTS_READ = "receipts.read"
RECEIPTS_WRITE = "receipts.write"
GRANTS_READ = "grants.read"
GRANTS_WRITE = "grants.write"
API_TOKENS_READ = "api_tokens.read"
API_TOKENS_WRITE = "api_tokens.write"

# --- Legacy aliases (still stored / checked; imply write + read) ------------

LOCATIONS_MANAGE = "locations.manage"
CATALOG_MANAGE = "catalog.manage"
SUPPLIERS_MANAGE = "suppliers.manage"
STOCK_CONSUME = "stock.consume"
PROCUREMENT_REQUESTS = "procurement.requests"
PROCUREMENT_ORDERS = "procurement.orders"
PROCUREMENT_RECEIVE = "procurement.receive"
TRANSFERS_MANAGE = "transfers.manage"
LEDGER_CORRECT = "ledger.correct"
COUNTS_MANAGE = "counts.manage"
REPLENISHMENT_MANAGE = "replenishment.manage"
COMPLIANCE_MANAGE = "compliance.manage"
FEED_MILL_MANAGE = "feed_mill.manage"
RECEIPTS_INTAKE = "receipts.intake"
GRANTS_ASSIGN = "grants.assign"
API_TOKENS_MANAGE = "api_tokens.manage"

# --- Action / insights (already finer-grained) ------------------------------

PROCUREMENT_APPROVE = "procurement.approve"
REPLENISHMENT_APPROVE = "replenishment.approve"
INSIGHTS_VIEW = "insights.view"
INSIGHTS_COST_VIEW = "insights.cost.view"
INSIGHTS_CONFIGURE = "insights.configure"
INSIGHTS_SCOPE_ASSIGN = "insights.scope.assign"
INSIGHTS_EXPORT = "insights.export"

# (read, write, legacy_write_aliases…)
_MODULE_RW: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (LOCATIONS_READ, LOCATIONS_WRITE, (LOCATIONS_MANAGE,)),
    (CATALOG_READ, CATALOG_WRITE, (CATALOG_MANAGE,)),
    (SUPPLIERS_READ, SUPPLIERS_WRITE, (SUPPLIERS_MANAGE,)),
    (STOCK_READ, STOCK_WRITE, (STOCK_CONSUME,)),
    (PROCUREMENT_REQUESTS_READ, PROCUREMENT_REQUESTS_WRITE, (PROCUREMENT_REQUESTS,)),
    (PROCUREMENT_ORDERS_READ, PROCUREMENT_ORDERS_WRITE, (PROCUREMENT_ORDERS,)),
    (PROCUREMENT_RECEIVE_READ, PROCUREMENT_RECEIVE_WRITE, (PROCUREMENT_RECEIVE,)),
    (TRANSFERS_READ, TRANSFERS_WRITE, (TRANSFERS_MANAGE,)),
    (LEDGER_READ, LEDGER_WRITE, (LEDGER_CORRECT,)),
    (COUNTS_READ, COUNTS_WRITE, (COUNTS_MANAGE,)),
    (REPLENISHMENT_READ, REPLENISHMENT_WRITE, (REPLENISHMENT_MANAGE,)),
    (COMPLIANCE_READ, COMPLIANCE_WRITE, (COMPLIANCE_MANAGE,)),
    (FEED_MILL_READ, FEED_MILL_WRITE, (FEED_MILL_MANAGE,)),
    (RECEIPTS_READ, RECEIPTS_WRITE, (RECEIPTS_INTAKE,)),
    (GRANTS_READ, GRANTS_WRITE, (GRANTS_ASSIGN,)),
    (API_TOKENS_READ, API_TOKENS_WRITE, (API_TOKENS_MANAGE,)),
)

# Codes that satisfy a required permission (held ∩ equivalents ≠ ∅).
_SATISFIERS: dict[str, frozenset[str]] = {}
for _read, _write, _legacy in _MODULE_RW:
    _SATISFIERS[_read] = frozenset({_read, _write, *_legacy})
    _SATISFIERS[_write] = frozenset({_write, *_legacy})
    for _code in _legacy:
        _SATISFIERS[_code] = frozenset({_code, _write})


def permission_satisfied(held: frozenset[str] | set[str], needed: str) -> bool:
    """True when ``held`` grants ``needed``, including read←write and legacy aliases."""
    equivalents = _SATISFIERS.get(needed)
    if equivalents is None:
        return needed in held
    return not held.isdisjoint(equivalents)


def expand_permissions(held: frozenset[str] | set[str]) -> frozenset[str]:
    """Expand legacy/write grants into explicit read+write for clients and listings."""
    out = set(held)
    for read, write, legacy in _MODULE_RW:
        if write in held or held.intersection(legacy):
            out.add(read)
            out.add(write)
        elif read in held:
            out.add(read)
    return frozenset(out)


# (code, short label). Order is the admin checklist order.
PERMISSION_CATALOG: tuple[tuple[str, str], ...] = (
    (LOCATIONS_READ, "Locations — read"),
    (LOCATIONS_WRITE, "Locations — write"),
    (CATALOG_READ, "Catalog — read"),
    (CATALOG_WRITE, "Catalog — write"),
    (SUPPLIERS_READ, "Suppliers — read"),
    (SUPPLIERS_WRITE, "Suppliers — write"),
    (STOCK_READ, "Consume stock — read"),
    (STOCK_WRITE, "Consume stock — write"),
    (PROCUREMENT_REQUESTS_READ, "Purchase requests — read"),
    (PROCUREMENT_REQUESTS_WRITE, "Purchase requests — write"),
    (PROCUREMENT_ORDERS_READ, "Purchase orders — read"),
    (PROCUREMENT_ORDERS_WRITE, "Purchase orders — write"),
    (PROCUREMENT_RECEIVE_READ, "Receive at site — read"),
    (PROCUREMENT_RECEIVE_WRITE, "Receive at site — write"),
    (PROCUREMENT_APPROVE, "Approve purchase requests"),
    (TRANSFERS_READ, "Transfers — read"),
    (TRANSFERS_WRITE, "Transfers — write"),
    (LEDGER_READ, "Ledger corrections — read"),
    (LEDGER_WRITE, "Ledger corrections — write"),
    (COUNTS_READ, "Inventory counts — read"),
    (COUNTS_WRITE, "Inventory counts — write"),
    (REPLENISHMENT_READ, "Replenishment — read"),
    (REPLENISHMENT_WRITE, "Replenishment — write"),
    (REPLENISHMENT_APPROVE, "Approve replenishment"),
    (COMPLIANCE_READ, "Compliance — read"),
    (COMPLIANCE_WRITE, "Compliance — write"),
    (FEED_MILL_READ, "Feed mill — read"),
    (FEED_MILL_WRITE, "Feed mill — write"),
    (RECEIPTS_READ, "Receipt intake — read"),
    (RECEIPTS_WRITE, "Receipt intake — write"),
    (GRANTS_READ, "Role grants — read"),
    (GRANTS_WRITE, "Role grants — write"),
    (INSIGHTS_VIEW, "View insights"),
    (INSIGHTS_COST_VIEW, "View insights costs"),
    (INSIGHTS_CONFIGURE, "Configure insights"),
    (INSIGHTS_SCOPE_ASSIGN, "Assign insights scope"),
    (INSIGHTS_EXPORT, "Export insights"),
    (API_TOKENS_READ, "API access tokens — read"),
    (API_TOKENS_WRITE, "API access tokens — write"),
)

_LEGACY_CODES: frozenset[str] = frozenset(code for _read, _write, legacy in _MODULE_RW for code in legacy)

PERMISSION_CODES: frozenset[str] = frozenset(code for code, _label in PERMISSION_CATALOG) | _LEGACY_CODES

# Reads that several independent write caps share. List/get use any-of these.
PROCUREMENT_PO_READ: frozenset[str] = frozenset(
    {
        PROCUREMENT_ORDERS,
        PROCUREMENT_ORDERS_READ,
        PROCUREMENT_ORDERS_WRITE,
        PROCUREMENT_RECEIVE,
        PROCUREMENT_RECEIVE_READ,
        PROCUREMENT_RECEIVE_WRITE,
    }
)
PROCUREMENT_SUPPLIER_READ: frozenset[str] = frozenset(
    {
        PROCUREMENT_ORDERS,
        PROCUREMENT_ORDERS_READ,
        PROCUREMENT_ORDERS_WRITE,
        PROCUREMENT_RECEIVE,
        PROCUREMENT_RECEIVE_READ,
        PROCUREMENT_RECEIVE_WRITE,
        RECEIPTS_INTAKE,
        RECEIPTS_READ,
        RECEIPTS_WRITE,
        CATALOG_MANAGE,
        CATALOG_READ,
        CATALOG_WRITE,
        SUPPLIERS_MANAGE,
        SUPPLIERS_READ,
        SUPPLIERS_WRITE,
    }
)
PROCUREMENT_REQUEST_READ: frozenset[str] = frozenset(
    {
        PROCUREMENT_REQUESTS,
        PROCUREMENT_REQUESTS_READ,
        PROCUREMENT_REQUESTS_WRITE,
        PROCUREMENT_APPROVE,
        PROCUREMENT_ORDERS,
        PROCUREMENT_ORDERS_READ,
        PROCUREMENT_ORDERS_WRITE,
    }
)
VFD_READ: frozenset[str] = frozenset(
    {
        COMPLIANCE_MANAGE,
        COMPLIANCE_READ,
        COMPLIANCE_WRITE,
        STOCK_CONSUME,
        STOCK_READ,
        STOCK_WRITE,
    }
)

# inventory_manager keeps every operational module it already reached, including
# all three procurement sections. Approval stays with the approver role.
_INVENTORY_MANAGER: frozenset[str] = frozenset(
    {
        LOCATIONS_READ,
        LOCATIONS_WRITE,
        CATALOG_READ,
        CATALOG_WRITE,
        SUPPLIERS_READ,
        SUPPLIERS_WRITE,
        STOCK_READ,
        STOCK_WRITE,
        PROCUREMENT_REQUESTS_READ,
        PROCUREMENT_REQUESTS_WRITE,
        PROCUREMENT_ORDERS_READ,
        PROCUREMENT_ORDERS_WRITE,
        PROCUREMENT_RECEIVE_READ,
        PROCUREMENT_RECEIVE_WRITE,
        TRANSFERS_READ,
        TRANSFERS_WRITE,
        LEDGER_READ,
        LEDGER_WRITE,
        COUNTS_READ,
        COUNTS_WRITE,
        REPLENISHMENT_READ,
        REPLENISHMENT_WRITE,
        FEED_MILL_READ,
        FEED_MILL_WRITE,
        RECEIPTS_READ,
        RECEIPTS_WRITE,
        GRANTS_READ,
        GRANTS_WRITE,
    }
)

# Approver may raise and decide requests, and decide replenishment. Not orders
# or receiving.
_APPROVER: frozenset[str] = frozenset(
    {
        PROCUREMENT_REQUESTS_READ,
        PROCUREMENT_REQUESTS_WRITE,
        PROCUREMENT_APPROVE,
        REPLENISHMENT_READ,
        REPLENISHMENT_APPROVE,
    }
)

_VETERINARIAN: frozenset[str] = frozenset({COMPLIANCE_READ, COMPLIANCE_WRITE})

# Director reads Insights including money. Configuring thresholds and assigning
# other people's scope stay with tenant_admin or a custom role.
_DIRECTOR: frozenset[str] = frozenset({INSIGHTS_VIEW, INSIGHTS_COST_VIEW})

_PROCUREMENT_REQUESTS_ROLE: frozenset[str] = frozenset({PROCUREMENT_REQUESTS_READ, PROCUREMENT_REQUESTS_WRITE})
_PROCUREMENT_ORDERS_ROLE: frozenset[str] = frozenset({PROCUREMENT_ORDERS_READ, PROCUREMENT_ORDERS_WRITE})
_PROCUREMENT_RECEIVE_ROLE: frozenset[str] = frozenset({PROCUREMENT_RECEIVE_READ, PROCUREMENT_RECEIVE_WRITE})

BUILTIN_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_DISPATCH: _INVENTORY_MANAGER,
    ROLE_APPROVER: _APPROVER,
    ROLE_VETERINARIAN: _VETERINARIAN,
    ROLE_PROCUREMENT_REQUESTS: _PROCUREMENT_REQUESTS_ROLE,
    ROLE_PROCUREMENT_ORDERS: _PROCUREMENT_ORDERS_ROLE,
    ROLE_PROCUREMENT_RECEIVE: _PROCUREMENT_RECEIVE_ROLE,
    ROLE_DIRECTOR: _DIRECTOR,
}


def permissions_for_role(
    role_code: str,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> frozenset[str]:
    """Built-in capabilities plus any rows stored for this role code (expanded)."""
    extra = frozenset() if stored is None else stored.get(role_code, frozenset())
    raw = BUILTIN_ROLE_PERMISSIONS.get(role_code, frozenset()) | extra
    return expand_permissions(raw)
