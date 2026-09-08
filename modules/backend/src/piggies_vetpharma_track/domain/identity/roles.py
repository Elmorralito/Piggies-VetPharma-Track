"""Canonical role codes used by site-scoped authorization (FR-1.4)."""

from __future__ import annotations

# Approver actor: replenishment and inventory-adjustment approval within a site.
ROLE_APPROVER = "approver"

# Inventory manager actor: catalog/purchasing/dispatch within an assigned site.
ROLE_DISPATCH = "inventory_manager"
