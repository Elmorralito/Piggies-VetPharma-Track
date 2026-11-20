"""Permission catalog. Roles bundle these; grants assign a role at a site.

Built-in role codes keep their historical capabilities here so existing grants
keep working. A custom role has no built-in set; its capabilities are the
``role_permission`` rows stored for that code.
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

LOCATIONS_MANAGE = "locations.manage"
CATALOG_MANAGE = "catalog.manage"
SUPPLIERS_MANAGE = "suppliers.manage"
STOCK_CONSUME = "stock.consume"
PROCUREMENT_REQUESTS = "procurement.requests"
PROCUREMENT_ORDERS = "procurement.orders"
PROCUREMENT_RECEIVE = "procurement.receive"
PROCUREMENT_APPROVE = "procurement.approve"
TRANSFERS_MANAGE = "transfers.manage"
LEDGER_CORRECT = "ledger.correct"
COUNTS_MANAGE = "counts.manage"
REPLENISHMENT_MANAGE = "replenishment.manage"
REPLENISHMENT_APPROVE = "replenishment.approve"
COMPLIANCE_MANAGE = "compliance.manage"
FEED_MILL_MANAGE = "feed_mill.manage"
RECEIPTS_INTAKE = "receipts.intake"
GRANTS_ASSIGN = "grants.assign"
INSIGHTS_VIEW = "insights.view"
INSIGHTS_COST_VIEW = "insights.cost.view"
INSIGHTS_CONFIGURE = "insights.configure"
INSIGHTS_SCOPE_ASSIGN = "insights.scope.assign"
INSIGHTS_EXPORT = "insights.export"
API_TOKENS_MANAGE = "api_tokens.manage"

# (code, short label). Order is the admin checklist order.
PERMISSION_CATALOG: tuple[tuple[str, str], ...] = (
    (LOCATIONS_MANAGE, "Locations"),
    (CATALOG_MANAGE, "Catalog"),
    (SUPPLIERS_MANAGE, "Suppliers"),
    (STOCK_CONSUME, "Consume stock"),
    (PROCUREMENT_REQUESTS, "Purchase requests"),
    (PROCUREMENT_ORDERS, "Purchase orders"),
    (PROCUREMENT_RECEIVE, "Receive at site"),
    (PROCUREMENT_APPROVE, "Approve purchase requests"),
    (TRANSFERS_MANAGE, "Transfers"),
    (LEDGER_CORRECT, "Ledger corrections (movements, POs, transfers, audit)"),
    (COUNTS_MANAGE, "Inventory counts"),
    (REPLENISHMENT_MANAGE, "Replenishment"),
    (REPLENISHMENT_APPROVE, "Approve replenishment"),
    (COMPLIANCE_MANAGE, "Compliance"),
    (FEED_MILL_MANAGE, "Feed mill"),
    (RECEIPTS_INTAKE, "Receipt intake"),
    (GRANTS_ASSIGN, "Assign role grants"),
    (INSIGHTS_VIEW, "View insights"),
    (INSIGHTS_COST_VIEW, "View insights costs"),
    (INSIGHTS_CONFIGURE, "Configure insights"),
    (INSIGHTS_SCOPE_ASSIGN, "Assign insights scope"),
    (INSIGHTS_EXPORT, "Export insights"),
    (API_TOKENS_MANAGE, "API access tokens"),
)

PERMISSION_CODES: frozenset[str] = frozenset(code for code, _label in PERMISSION_CATALOG)

# Reads that several independent write caps share. List/get use any-of these.
PROCUREMENT_PO_READ: frozenset[str] = frozenset({PROCUREMENT_ORDERS, PROCUREMENT_RECEIVE})
PROCUREMENT_SUPPLIER_READ: frozenset[str] = frozenset(
    {
        PROCUREMENT_ORDERS,
        PROCUREMENT_RECEIVE,
        RECEIPTS_INTAKE,
        CATALOG_MANAGE,
        SUPPLIERS_MANAGE,
    }
)
PROCUREMENT_REQUEST_READ: frozenset[str] = frozenset({PROCUREMENT_REQUESTS, PROCUREMENT_APPROVE, PROCUREMENT_ORDERS})
VFD_READ: frozenset[str] = frozenset({COMPLIANCE_MANAGE, STOCK_CONSUME})

# inventory_manager keeps every operational module it already reached, including
# all three procurement sections. Approval stays with the approver role.
_INVENTORY_MANAGER: frozenset[str] = frozenset(
    {
        LOCATIONS_MANAGE,
        CATALOG_MANAGE,
        SUPPLIERS_MANAGE,
        STOCK_CONSUME,
        PROCUREMENT_REQUESTS,
        PROCUREMENT_ORDERS,
        PROCUREMENT_RECEIVE,
        TRANSFERS_MANAGE,
        LEDGER_CORRECT,
        COUNTS_MANAGE,
        REPLENISHMENT_MANAGE,
        FEED_MILL_MANAGE,
        RECEIPTS_INTAKE,
        GRANTS_ASSIGN,
    }
)

# Approver may raise and decide requests, and decide replenishment. Not orders
# or receiving.
_APPROVER: frozenset[str] = frozenset(
    {
        PROCUREMENT_REQUESTS,
        PROCUREMENT_APPROVE,
        REPLENISHMENT_APPROVE,
    }
)

_VETERINARIAN: frozenset[str] = frozenset({COMPLIANCE_MANAGE})

# Director reads Insights including money. Configuring thresholds and assigning
# other people's scope stay with tenant_admin or a custom role.
_DIRECTOR: frozenset[str] = frozenset({INSIGHTS_VIEW, INSIGHTS_COST_VIEW})

BUILTIN_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_DISPATCH: _INVENTORY_MANAGER,
    ROLE_APPROVER: _APPROVER,
    ROLE_VETERINARIAN: _VETERINARIAN,
    ROLE_PROCUREMENT_REQUESTS: frozenset({PROCUREMENT_REQUESTS}),
    ROLE_PROCUREMENT_ORDERS: frozenset({PROCUREMENT_ORDERS}),
    ROLE_PROCUREMENT_RECEIVE: frozenset({PROCUREMENT_RECEIVE}),
    ROLE_DIRECTOR: _DIRECTOR,
}


def permissions_for_role(
    role_code: str,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> frozenset[str]:
    """Built-in capabilities plus any rows stored for this role code."""
    extra = frozenset() if stored is None else stored.get(role_code, frozenset())
    return BUILTIN_ROLE_PERMISSIONS.get(role_code, frozenset()) | extra
