"""Unit tests for Apache Superset Guest JWT minting and RLS predicate generation."""

from __future__ import annotations

from uuid import UUID

import jwt
import pytest

from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccess
from piggies_vetpharma_track.application.use_cases.insights_superset_embed import (
    DASHBOARD_UUIDS_COST,
    DASHBOARD_UUIDS_QTY_ONLY,
    MintSupersetEmbedTokenHandler,
    build_superset_rls_clauses,
)
from piggies_vetpharma_track.domain.configuration import EffectiveSettings
from piggies_vetpharma_track.domain.insights import (
    InsightsFeatureDisabledError,
    InsightsFilters,
    InsightsScopeForbiddenError,
    ResolvedScope,
)

_TENANT = UUID("11111111-1111-4111-8111-111111111111")
_USER = UUID("22222222-2222-4222-8222-222222222222")
_SITE_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
_SITE_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
_SECRET = "super-secret-guest-jwt-signing-key-32-chars"


class _StubAccessResolver:
    def __init__(self, access: InsightsAccess) -> None:
        self._access = access

    def resolve(self, *, tenant_id: UUID, user_id: UUID) -> InsightsAccess:
        assert tenant_id == _TENANT
        assert user_id == _USER
        return self._access


def _make_access(
    *,
    site_ids: frozenset[UUID] | None = None,
    can_see_cost: bool = True,
    compliance_enabled: bool = True,
) -> InsightsAccess:
    return InsightsAccess(
        mode="tenant" if site_ids is None else "inherit_grants",
        scope=ResolvedScope(
            site_ids=site_ids,
            barn_ids=None,
            item_ids=None,
            item_classes=None,
            supplier_ids=None,
        ),
        can_see_cost=can_see_cost,
        settings=EffectiveSettings(),
        compliance_enabled=compliance_enabled,
    )


_REF = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
_STAGE = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")


def test_build_superset_rls_clauses_scopes_tenant_and_sites() -> None:
    access = _make_access(site_ids=frozenset({_SITE_A, _SITE_B}))
    clauses = build_superset_rls_clauses(
        tenant_id=_TENANT,
        access=access,
        filters=InsightsFilters(
            site_ids=frozenset({_SITE_A}),
            item_classes=frozenset({"medical_product"}),
            reference_product_ids=frozenset({_REF}),
            stage_ids=frozenset({_STAGE}),
        ),
    )
    assert clauses[0] == f"tenant_id = '{_TENANT}'"
    assert f"site_id IN ('{_SITE_A}')" in clauses
    assert "item_class IN ('medical_product')" in clauses
    assert f"reference_product_id IN ('{_REF}')" in clauses
    assert f"stage_id IN ('{_STAGE}')" in clauses


def test_build_superset_rls_clauses_fails_closed_when_horizon_disjoint_or_empty() -> None:
    access = _make_access(site_ids=frozenset({_SITE_A}))
    with pytest.raises(InsightsScopeForbiddenError):
        build_superset_rls_clauses(
            tenant_id=_TENANT,
            access=access,
            filters=InsightsFilters(site_ids=frozenset({_SITE_B})),
        )

    empty_access = _make_access(site_ids=frozenset())
    clauses = build_superset_rls_clauses(tenant_id=_TENANT, access=empty_access)
    assert clauses == (f"tenant_id = '{_TENANT}'", "1 = 0")


def test_mint_superset_embed_token_selects_cost_vs_qty_dashboard() -> None:
    cost_handler = MintSupersetEmbedTokenHandler(
        access=_StubAccessResolver(_make_access(can_see_cost=True)),  # type: ignore[arg-type]
        enabled=True,
        superset_public_url="/bi",
        guest_token_secret=_SECRET,
        exp_seconds=300,
    )
    cost_res = cost_handler.handle(tenant_id=_TENANT, user_id=_USER, dashboard_kind="overview")
    assert cost_res.enabled is True
    assert cost_res.cost_visible is True
    assert cost_res.dashboard_id == DASHBOARD_UUIDS_COST["overview"]
    assert cost_res.guest_token is not None
    decoded = jwt.decode(cost_res.guest_token, _SECRET, algorithms=["HS256"], audience="piggies-superset")
    assert decoded["resources"] == [{"type": "dashboard", "id": DASHBOARD_UUIDS_COST["overview"]}]
    assert decoded["rls_rules"] == [{"clause": f"tenant_id = '{_TENANT}'"}]

    qty_handler = MintSupersetEmbedTokenHandler(
        access=_StubAccessResolver(_make_access(can_see_cost=False)),  # type: ignore[arg-type]
        enabled=True,
        superset_public_url="/bi",
        guest_token_secret=_SECRET,
    )
    qty_res = qty_handler.handle(tenant_id=_TENANT, user_id=_USER, dashboard_kind="overview")
    assert qty_res.cost_visible is False
    assert qty_res.dashboard_id == DASHBOARD_UUIDS_QTY_ONLY["overview"]


def test_mint_superset_embed_token_gates_expiry_on_compliance_module() -> None:
    handler = MintSupersetEmbedTokenHandler(
        access=_StubAccessResolver(_make_access(compliance_enabled=False)),  # type: ignore[arg-type]
        enabled=True,
        superset_public_url="/bi",
        guest_token_secret=_SECRET,
    )
    with pytest.raises(InsightsFeatureDisabledError):
        handler.handle(tenant_id=_TENANT, user_id=_USER, dashboard_kind="expiry")
