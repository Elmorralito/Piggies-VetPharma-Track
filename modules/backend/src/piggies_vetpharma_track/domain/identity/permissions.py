"""Permission catalog. Roles bundle these; grants assign a role at a site.

Built-in role codes keep their historical capabilities here so existing grants
keep working. A custom role has no built-in set; its capabilities are the
``role_permission`` rows stored for that code.
"""

from __future__ import annotations

from collections.abc import Mapping

LOCATIONS_MANAGE = "locations.manage"
CATALOG_MANAGE = "catalog.manage"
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

# (code, short label). Order is the admin checklist order.
PERMISSION_CATALOG: tuple[tuple[str, str], ...] = (
    (LOCATIONS_MANAGE, "Locations"),
    (CATALOG_MANAGE, "Catalog"),
    (STOCK_CONSUME, "Consume stock"),
    (PROCUREMENT_REQUESTS, "Purchase requests"),
    (PROCUREMENT_ORDERS, "Purchase orders"),
    (PROCUREMENT_RECEIVE, "Receive at site"),
    (PROCUREMENT_APPROVE, "Approve purchase requests"),
    (TRANSFERS_MANAGE, "Transfers"),
    (LEDGER_CORRECT, "Ledger corrections"),
    (COUNTS_MANAGE, "Inventory counts"),
    (REPLENISHMENT_MANAGE, "Replenishment"),
    (REPLENISHMENT_APPROVE, "Approve replenishment"),
    (COMPLIANCE_MANAGE, "Compliance"),
    (FEED_MILL_MANAGE, "Feed mill"),
    (RECEIPTS_INTAKE, "Receipt intake"),
    (GRANTS_ASSIGN, "Assign role grants"),
)

PERMISSION_CODES: frozenset[str] = frozenset(code for code, _label in PERMISSION_CATALOG)

# inventory_manager keeps every operational module it already reached, including
# all three procurement sections. Approval stays with the approver role.
_INVENTORY_MANAGER: frozenset[str] = frozenset(
    {
        LOCATIONS_MANAGE,
        CATALOG_MANAGE,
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

BUILTIN_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "inventory_manager": _INVENTORY_MANAGER,
    "approver": _APPROVER,
    "veterinarian": _VETERINARIAN,
}


def permissions_for_role(
    role_code: str,
    stored: Mapping[str, frozenset[str]] | None = None,
) -> frozenset[str]:
    """Built-in capabilities plus any rows stored for this role code."""
    extra = frozenset() if stored is None else stored.get(role_code, frozenset())
    return BUILTIN_ROLE_PERMISSIONS.get(role_code, frozenset()) | extra
