"""Phase 2 use case: permission-gated on-demand Replenishment draft prioritization."""

from __future__ import annotations

import time
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    ChoiceQuestion,
    DecisionModelPort,
    ScoreAnswer,
    ScoreQuestion,
    SystemOneQuestion,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import (
    LocationScopeRef,
    LocationSiteResolver,
)
from piggies_vetpharma_track.application.ports.pagination import PageRequest
from piggies_vetpharma_track.application.ports.replenishment_request import (
    ReplenishmentRequestSnapshot,
    ReplenishmentRequestWriter,
)
from piggies_vetpharma_track.application.ports.site_role_grant_repository import SiteRoleGrantRepository
from piggies_vetpharma_track.application.ports.stock_policy import StockPolicySnapshot, StockPolicyWriter
from piggies_vetpharma_track.application.ports.stock_query import StockOnHandQuery, StockQuery
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.authorization import has_tenant_admin
from piggies_vetpharma_track.domain.identity.errors import AuthorizationError
from piggies_vetpharma_track.domain.identity.permissions import (
    REPLENISHMENT_APPROVE,
    REPLENISHMENT_MANAGE,
    permission_satisfied,
    permissions_for_role,
)
from piggies_vetpharma_track.domain.replenishment.kev_prioritizer import (
    DraftTriageContext,
    ReplenishmentPrioritizationResult,
    build_replenishment_triage_questions,
    deterministic_replenishment_fallback,
    synthesize_replenishment_kev_prioritization,
)

_ZERO = Decimal("0")


class PrioritizeReplenishmentDraftsHandler:
    """Score pending ``draft`` replenishment requests within the caller's authorized sites."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        *,
        requests: ReplenishmentRequestWriter,
        policies: StockPolicyWriter,
        stock: StockQuery,
        locations: LocationSiteResolver,
        grants: SiteRoleGrantRepository,
        decision_model: DecisionModelPort,
    ) -> None:
        self._requests = requests
        self._policies = policies
        self._stock = stock
        self._locations = locations
        self._grants = grants
        self._decision_model = decision_model

    def _authorized_scope(self, context: AuthContext) -> tuple[bool, set[UUID]]:
        """Resolve whether caller is tenant admin and which sites permit replenishment review."""
        grants = self._grants.list_for_user(tenant_id=context.tenant_id, user_id=context.user_id)
        stored = self._grants.stored_permissions(tenant_id=context.tenant_id)
        is_admin = has_tenant_admin(grants)
        authorized_sites = {
            grant.site_id
            for grant in grants
            if grant.site_id is not None
            and (
                permission_satisfied(permissions_for_role(grant.role_code, stored), REPLENISHMENT_MANAGE)
                or permission_satisfied(permissions_for_role(grant.role_code, stored), REPLENISHMENT_APPROVE)
            )
        }
        if not is_admin and not authorized_sites:
            raise AuthorizationError(
                message="Replenishment prioritization requires replenishment.manage or replenishment.approve",
                details={"permissions": [REPLENISHMENT_MANAGE, REPLENISHMENT_APPROVE]},
            )
        return is_admin, authorized_sites

    def _site_for_bin(self, tenant_id: UUID, bin_id: UUID, cache: dict[UUID, UUID]) -> UUID:
        """Resolve and memoize site ID for a bin within the current invocation."""
        if bin_id not in cache:
            cache[bin_id] = self._locations.resolve_site_id(
                tenant_id=tenant_id,
                location=LocationScopeRef(bin_id=bin_id),
            )
        return cache[bin_id]

    def _on_hand_for_bin(
        self,
        tenant_id: UUID,
        item_id: UUID,
        bin_id: UUID,
        cache: dict[tuple[UUID, UUID], Decimal],
    ) -> Decimal:
        """Read and memoize on-hand stock for an ``(item_id, bin_id)`` pair."""
        key = (item_id, bin_id)
        if key not in cache:
            cache[key] = self._stock.stock_on_hand(
                tenant_id=tenant_id,
                query=StockOnHandQuery(item_id=item_id, bin_id=bin_id),
            ).quantity
        return cache[key]

    def _build_draft_context(
        self,
        *,
        tenant_id: UUID,
        req: ReplenishmentRequestSnapshot,
        site_id: UUID,
        policy: StockPolicySnapshot | None,
        peer_policies: list[StockPolicySnapshot],
        authorized_sites: set[UUID] | None,
        caches: tuple[dict[UUID, UUID], dict[tuple[UUID, UUID], Decimal]],
    ) -> DraftTriageContext:
        """Build one ``DraftTriageContext`` without leaking unauthorized peer site balances."""
        site_cache, on_hand_cache = caches
        peer_excess = False
        for peer_policy in peer_policies:
            if peer_policy.bin_id == req.bin_id or not peer_policy.is_active:
                continue
            peer_site = self._site_for_bin(tenant_id, peer_policy.bin_id, site_cache)
            if (authorized_sites is not None and peer_site not in authorized_sites) or peer_site == site_id:
                continue
            if self._on_hand_for_bin(tenant_id, req.item_id, peer_policy.bin_id, on_hand_cache) > (
                peer_policy.reorder_point + req.suggested_qty
            ):
                peer_excess = True
                break

        return DraftTriageContext(
            request_id=req.request_id,
            item_id=req.item_id,
            bin_id=req.bin_id,
            suggested_qty=req.suggested_qty,
            quantity_uom=req.quantity_uom,
            on_hand=self._on_hand_for_bin(tenant_id, req.item_id, req.bin_id, on_hand_cache),
            reorder_point=policy.reorder_point if policy else _ZERO,
            average_daily_demand=policy.average_daily_demand if policy else _ZERO,
            lead_time_days=policy.lead_time_days if policy else _ZERO,
            safety_stock=policy.safety_stock if policy else _ZERO,
            peer_excess_available=peer_excess,
        )

    def _policy_indexes(
        self, tenant_id: UUID
    ) -> tuple[dict[UUID, StockPolicySnapshot], dict[UUID, list[StockPolicySnapshot]]]:
        """Load tenant stock policies indexed by policy ID and item ID."""
        by_id = {p.policy_id: p for p in self._policies.list(tenant_id=tenant_id)}
        by_item: dict[UUID, list[StockPolicySnapshot]] = {}
        for item_policy in by_id.values():
            by_item.setdefault(item_policy.item_id, []).append(item_policy)
        return by_id, by_item

    def _collect_draft_contexts(
        self,
        *,
        context: AuthContext,
        is_admin: bool,
        authorized_sites: set[UUID],
        capped_limit: int,
    ) -> list[DraftTriageContext]:
        """Collect up to ``capped_limit`` authorized draft contexts with memoized stock/site reads."""
        policies_by_id, policies_by_item = self._policy_indexes(context.tenant_id)
        caches: tuple[dict[UUID, UUID], dict[tuple[UUID, UUID], Decimal]] = ({}, {})
        scoped_sites = None if is_admin else authorized_sites
        draft_contexts: list[DraftTriageContext] = []
        cursor: str | None = None
        for _page_idx in range(5):
            page = self._requests.list(
                tenant_id=context.tenant_id,
                page=PageRequest(limit=100, cursor=cursor),
                status="draft",
            )
            for req in page.items:
                site_id = self._site_for_bin(context.tenant_id, req.bin_id, caches[0])
                if scoped_sites is not None and site_id not in scoped_sites:
                    continue
                draft_contexts.append(
                    self._build_draft_context(
                        tenant_id=context.tenant_id,
                        req=req,
                        site_id=site_id,
                        policy=policies_by_id.get(req.stock_policy_id),
                        peer_policies=policies_by_item.get(req.item_id, []),
                        authorized_sites=scoped_sites,
                        caches=caches,
                    )
                )
                if len(draft_contexts) >= capped_limit:
                    return draft_contexts
            if page.next_cursor is None:
                break
            cursor = page.next_cursor
        return draft_contexts

    def handle(self, *, context: AuthContext, limit: int = 20) -> ReplenishmentPrioritizationResult:
        """Prioritize up to ``limit`` authorized draft requests using Kev-0.8B or fallback."""
        started = time.monotonic()
        is_admin, authorized_sites = self._authorized_scope(context)
        draft_contexts = self._collect_draft_contexts(
            context=context,
            is_admin=is_admin,
            authorized_sites=authorized_sites,
            capped_limit=max(1, min(limit, 20)),
        )
        if not draft_contexts:
            return ReplenishmentPrioritizationResult(
                source="deterministic_fallback",
                degraded=False,
                degraded_reason=None,
                drafts_evaluated=0,
                items=(),
                latency_ms=int((time.monotonic() - started) * 1000),
            )

        state, raw_questions = build_replenishment_triage_questions(draft_contexts)
        port_questions: dict[str, SystemOneQuestion] = {
            key: (
                ChoiceQuestion(instructions=spec["instructions"], criteria=spec["criteria"])
                if spec["type"] == "choice"
                else ScoreQuestion(
                    instructions=spec["instructions"],
                    criteria=tuple(spec["criteria"]),
                )
            )
            for key, spec in raw_questions.items()
        }
        response = self._decision_model.evaluate(state=state, questions=port_questions)
        if response is None:
            fallback = deterministic_replenishment_fallback(draft_contexts, degraded_reason="kev_unavailable")
            return ReplenishmentPrioritizationResult(
                source=fallback.source,
                degraded=fallback.degraded,
                degraded_reason=fallback.degraded_reason,
                drafts_evaluated=fallback.drafts_evaluated,
                items=fallback.items,
                latency_ms=int((time.monotonic() - started) * 1000),
            )

        scores = {k: ans.score for k, ans in response.answers.items() if isinstance(ans, ScoreAnswer)}
        choices = {
            k: (ans.choice, ans.confidence) for k, ans in response.answers.items() if isinstance(ans, ChoiceAnswer)
        }
        synthesized = synthesize_replenishment_kev_prioritization(
            draft_contexts,
            score_answers=scores,
            choice_answers=choices,
        )
        return ReplenishmentPrioritizationResult(
            source=synthesized.source,
            degraded=synthesized.degraded,
            degraded_reason=synthesized.degraded_reason,
            drafts_evaluated=synthesized.drafts_evaluated,
            items=synthesized.items,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
