"""Apache Superset Guest Token minting and deterministic Row-Level Security (RLS) builder."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

import jwt

from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccess, InsightsAccessResolver
from piggies_vetpharma_track.domain.insights import InsightsFeatureDisabledError, InsightsFilters, effective_filter

DashboardKind = Literal[
    "panel",
    "overview",
    "purchasing",
    "monthly",
    "stock",
    "waste",
    "expiry",
    "balance",
]

# Deterministic dashboard UUIDs matching stacks/piggies-reporting/addons/superset/assets/
DASHBOARD_UUIDS_COST: dict[DashboardKind, str] = {
    "panel": "c0a8140c-0001-4000-8000-000000000001",
    "overview": "c0a8140c-0002-4000-8000-000000000002",
    "purchasing": "c0a8140c-0003-4000-8000-000000000003",
    "monthly": "c0a8140c-0004-4000-8000-000000000004",
    "stock": "c0a8140c-0005-4000-8000-000000000005",
    "waste": "c0a8140c-0006-4000-8000-000000000006",
    "expiry": "c0a8140c-0007-4000-8000-000000000007",
    "balance": "c0a8140c-0008-4000-8000-000000000008",
}

# Quantity-only dashboard variants when the user lacks `insights.cost.view`
DASHBOARD_UUIDS_QTY_ONLY: dict[DashboardKind, str] = {
    "panel": "c0a8140c-0001-4000-8000-000000000101",
    "overview": "c0a8140c-0002-4000-8000-000000000102",
    "purchasing": "c0a8140c-0003-4000-8000-000000000103",
    "monthly": "c0a8140c-0004-4000-8000-000000000104",
    "stock": "c0a8140c-0005-4000-8000-000000000105",
    "waste": "c0a8140c-0006-4000-8000-000000000106",
    "expiry": "c0a8140c-0007-4000-8000-000000000107",
    "balance": "c0a8140c-0008-4000-8000-000000000108",
}


@dataclass(frozen=True, slots=True)
class SupersetRlsRule:
    """One SQL predicate injected by Superset into every v_bi_* dataset query."""

    clause: str
    dataset: int | None = None


@dataclass(frozen=True, slots=True)
class SupersetEmbedTokenResult:  # pylint: disable=too-many-instance-attributes
    """Signed Superset Guest JWT + dashboard target and resolved horizon metadata."""

    enabled: bool
    superset_public_url: str
    dashboard_kind: DashboardKind
    dashboard_id: str
    guest_token: str | None
    expires_in_seconds: int
    cost_visible: bool
    rls_clauses: tuple[str, ...]


def _uuid_in_clause(column: str, values: frozenset[UUID] | tuple[UUID, ...]) -> str:
    if not values:
        return "1 = 0"
    quoted = ", ".join(f"'{str(v)}'" for v in sorted(values, key=str))
    return f"{column} IN ({quoted})"


def _str_in_clause(column: str, values: frozenset[str] | tuple[str, ...]) -> str:
    if not values:
        return "1 = 0"
    escaped = ", ".join("'" + v.replace("'", "''") + "'" for v in sorted(values))
    return f"{column} IN ({escaped})"


def build_superset_rls_clauses(
    *,
    tenant_id: UUID,
    access: InsightsAccess,
    filters: InsightsFilters | None = None,
) -> tuple[str, ...]:
    """Build fail-closed SQL RLS clauses from the caller's resolved horizon and optional URL filters."""
    clauses: list[str] = [f"tenant_id = '{tenant_id}'"]
    resolved = effective_filter(access.scope, filters or InsightsFilters())
    if resolved is None or access.scope.is_empty:
        clauses.append("1 = 0")
        return tuple(clauses)

    if resolved.site_ids is not None:
        clauses.append(_uuid_in_clause("site_id", resolved.site_ids))
    if resolved.barn_ids is not None:
        clauses.append(_uuid_in_clause("barn_id", resolved.barn_ids))
    if resolved.item_ids is not None:
        clauses.append(_uuid_in_clause("item_id", resolved.item_ids))
    if resolved.item_classes is not None:
        clauses.append(_str_in_clause("item_class", resolved.item_classes))
    if resolved.reference_product_ids is not None:
        clauses.append(_uuid_in_clause("reference_product_id", resolved.reference_product_ids))
    if resolved.supplier_ids is not None:
        clauses.append(_uuid_in_clause("supplier_id", resolved.supplier_ids))
    if resolved.stage_ids is not None:
        clauses.append(_uuid_in_clause("stage_id", resolved.stage_ids))
    return tuple(clauses)


class MintSupersetEmbedTokenHandler:
    """Resolve caller Insights horizon and mint an HS256 Guest JWT for @superset-ui/embedded-sdk."""

    def __init__(
        self,
        *,
        access: InsightsAccessResolver,
        enabled: bool,
        superset_public_url: str,
        guest_token_secret: str,
        exp_seconds: int = 300,
        audience: str = "piggies-superset",
    ) -> None:
        self._access = access
        self._enabled = enabled
        self._superset_public_url = superset_public_url
        self._secret = guest_token_secret
        self._exp_seconds = exp_seconds
        self._audience = audience

    def handle(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        dashboard_kind: DashboardKind,
        filters: InsightsFilters | None = None,
    ) -> SupersetEmbedTokenResult:
        access = self._access.resolve(tenant_id=tenant_id, user_id=user_id)
        if dashboard_kind == "expiry" and not access.compliance_enabled:
            raise InsightsFeatureDisabledError("compliance_module_enabled")

        dashboard_map = DASHBOARD_UUIDS_COST if access.can_see_cost else DASHBOARD_UUIDS_QTY_ONLY
        dashboard_id = dashboard_map[dashboard_kind]
        rls_clauses = build_superset_rls_clauses(tenant_id=tenant_id, access=access, filters=filters)

        if not self._enabled or not self._secret.strip():
            return SupersetEmbedTokenResult(
                enabled=False,
                superset_public_url=self._superset_public_url,
                dashboard_kind=dashboard_kind,
                dashboard_id=dashboard_id,
                guest_token=None,
                expires_in_seconds=self._exp_seconds,
                cost_visible=access.can_see_cost,
                rls_clauses=rls_clauses,
            )

        now = int(time.time())
        payload = {
            "user": {
                "username": f"piggies_{user_id}",
                "first_name": "Piggies",
                "last_name": "Operator",
            },
            "resources": [{"type": "dashboard", "id": dashboard_id}],
            "rls_rules": [{"clause": clause} for clause in rls_clauses],
            "iat": now,
            "exp": now + self._exp_seconds,
            "aud": self._audience,
            "type": "guest",
            "piggies_meta": {
                "tenant_id": str(tenant_id),
                "cost_visible": access.can_see_cost,
                "scope_mode": access.mode,
            },
        }
        token = jwt.encode(payload, self._secret, algorithm="HS256")
        return SupersetEmbedTokenResult(
            enabled=True,
            superset_public_url=self._superset_public_url,
            dashboard_kind=dashboard_kind,
            dashboard_id=dashboard_id,
            guest_token=token,
            expires_in_seconds=self._exp_seconds,
            cost_visible=access.can_see_cost,
            rls_clauses=rls_clauses,
        )
