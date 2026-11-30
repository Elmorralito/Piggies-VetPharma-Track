"""Receipt Intelligence AI line assist — on-demand and during extraction."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    ChoiceQuestion,
    DecisionModelPort,
    NoulAnswer,
    NoulQuestion,
    SystemOneQuestion,
)
from piggies_vetpharma_track.application.ports.location_site_resolver import LocationScopeRef
from piggies_vetpharma_track.application.ports.receipt_intelligence import ReceiptImportRepository
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteActionCommand,
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.receipt_ai_assist_feedback import (
    ListReceiptAiAssistFeedbackHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import RECEIPTS_WRITE
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import STATE_NEEDS_REVIEW
from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    PriorFeedbackHint,
    ReceiptAiAssistResult,
    ReceiptCandidateInput,
    ReceiptLineInput,
    build_receipt_line_triage_questions,
    dedupe_assist_catalog_claims,
    deterministic_receipt_line_fallback,
    select_receipt_lines_for_triage,
    synthesize_receipt_kev_triage,
)


def load_receipt_assist_candidates(
    imports: ReceiptImportRepository,
    *,
    tenant_id: UUID,
    supplier_id: UUID,
) -> tuple[ReceiptCandidateInput, ...]:
    """Supplier SKUs first, then org reference products not yet stocked for that supplier."""
    supplier_rows = imports.list_supplier_catalog_candidates(
        tenant_id=tenant_id,
        supplier_id=supplier_id,
    )
    supplier = tuple(
        ReceiptCandidateInput(
            item_id=cand.item_id,
            name=cand.name,
            base_uom=cand.base_uom,
            reference_product_id=cand.reference_product_id,
            item_class=cand.item_class,
            sack_weight=cand.sack_weight,
        )
        for cand in supplier_rows
    )
    seen_refs = {cand.reference_product_id for cand in supplier if cand.reference_product_id is not None}
    org = tuple(
        ReceiptCandidateInput(
            item_id=None,
            name=product.name,
            base_uom=product.base_uom,
            reference_product_id=product.reference_product_id,
            item_class=product.item_class,
        )
        for product in imports.list_org_reference_product_candidates(tenant_id=tenant_id)
        if product.reference_product_id not in seen_refs
    )
    return (*supplier, *org)


def empty_receipt_ai_assist(*, receipt_import_id: UUID, started: float | None = None) -> ReceiptAiAssistResult:
    """Empty non-degraded result when a receipt has no triageable lines."""
    started_at = time.monotonic() if started is None else started
    return ReceiptAiAssistResult(
        receipt_import_id=receipt_import_id,
        source="deterministic_fallback",
        degraded=False,
        degraded_reason=None,
        lines_evaluated=0,
        lines=(),
        latency_ms=int((time.monotonic() - started_at) * 1000),
    )


def evaluate_receipt_ai_assist(  # pylint: disable=too-many-arguments,too-many-locals
    *,
    decision_model: DecisionModelPort,
    receipt_import_id: UUID,
    extracted_lines: Sequence[ReceiptLineInput],
    candidates: Sequence[ReceiptCandidateInput],
    feedback_hints: Sequence[PriorFeedbackHint] = (),
    intake_context: str = "general",
) -> ReceiptAiAssistResult:
    """Classify merchandise + rescued OCR lines via Kev, with deterministic fallback.

    Used by the extraction worker (inline during read) and the on-demand AI assist endpoint.
    Optional ``feedback_hints`` are advisory only (store-and-review → next assist run).
    """
    started = time.monotonic()
    lines = select_receipt_lines_for_triage(extracted_lines, candidates=candidates)
    if not lines:
        return empty_receipt_ai_assist(receipt_import_id=receipt_import_id, started=started)

    state, raw_questions, ordinals = build_receipt_line_triage_questions(
        lines=lines,
        candidates=candidates,
        feedback_hints=feedback_hints,
        intake_context=intake_context,
    )
    port_questions: dict[str, SystemOneQuestion] = {
        key: (
            ChoiceQuestion(instructions=spec["instructions"], criteria=spec["criteria"])
            if spec["type"] == "choice"
            else NoulQuestion(instructions=spec["instructions"])
        )
        for key, spec in raw_questions.items()
    }
    response = decision_model.evaluate(state=state, questions=port_questions)
    if response is None:
        fallback = deterministic_receipt_line_fallback(
            receipt_import_id=receipt_import_id,
            lines=lines,
            candidates=candidates,
            degraded_reason="kev_unavailable",
            feedback_hints=feedback_hints,
            intake_context=intake_context,
        )
        return ReceiptAiAssistResult(
            receipt_import_id=fallback.receipt_import_id,
            source=fallback.source,
            degraded=fallback.degraded,
            degraded_reason=fallback.degraded_reason,
            lines_evaluated=fallback.lines_evaluated,
            lines=fallback.lines,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    synthesized = synthesize_receipt_kev_triage(
        receipt_import_id=receipt_import_id,
        lines=lines,
        candidates=candidates,
        candidate_ordinals_by_line=ordinals,
        choice_answers={
            k: (ans.choice, ans.confidence) for k, ans in response.answers.items() if isinstance(ans, ChoiceAnswer)
        },
        noul_answers={k: ans.noul for k, ans in response.answers.items() if isinstance(ans, NoulAnswer)},
        intake_context=intake_context,
        feedback_hints=feedback_hints,
    )
    all_suggestions = synthesized.lines
    if len(lines) > len(all_suggestions):
        all_suggestions = (
            *all_suggestions,
            *deterministic_receipt_line_fallback(
                receipt_import_id=receipt_import_id,
                lines=lines[len(all_suggestions) :],
                candidates=candidates,
                degraded_reason="batch_overflow_rule_fallback",
                feedback_hints=feedback_hints,
                intake_context=intake_context,
            ).lines,
        )
    # Re-dedupe after optional overflow merge so catalog claims stay unique across batches.
    all_suggestions = dedupe_assist_catalog_claims(all_suggestions)
    return ReceiptAiAssistResult(
        receipt_import_id=synthesized.receipt_import_id,
        source=synthesized.source,
        degraded=synthesized.degraded,
        degraded_reason=synthesized.degraded_reason,
        lines_evaluated=len(all_suggestions),
        lines=all_suggestions,
        latency_ms=int((time.monotonic() - started) * 1000),
    )


def serialize_receipt_ai_assist(result: ReceiptAiAssistResult) -> dict[str, Any]:
    """JSON-safe payload stored on ``receipt_extraction_run.ai_assist`` and returned by the API."""
    return {
        "receipt_import_id": str(result.receipt_import_id),
        "source": result.source,
        "degraded": result.degraded,
        "degraded_reason": result.degraded_reason,
        "lines_evaluated": result.lines_evaluated,
        "latency_ms": result.latency_ms,
        "lines": [
            {
                "line_index": line.line_index,
                "page_number": line.page_number,
                "raw_text": line.raw_text,
                "kind": line.kind,
                "kind_confidence": str(line.kind_confidence),
                "suggested_item_id": str(line.suggested_item_id) if line.suggested_item_id else None,
                "suggested_item_name": line.suggested_item_name,
                "suggested_reference_product_id": (
                    str(line.suggested_reference_product_id) if line.suggested_reference_product_id else None
                ),
                "match_confidence": str(line.match_confidence),
                "requires_medical_compliance_review": line.requires_medical_compliance_review,
                "medical_compliance_score": str(line.medical_compliance_score),
                "parser_miss": line.parser_miss,
                "pending_new_product": line.pending_new_product,
                "suggested_item_class": line.suggested_item_class,
                "suggested_uom": line.suggested_uom,
                "suggested_sack_weight": (
                    str(line.suggested_sack_weight) if line.suggested_sack_weight is not None else None
                ),
                "near_matches": [
                    {
                        "item_id": str(m.item_id) if m.item_id else None,
                        "name": m.name,
                        "score": str(m.score),
                        "reference_product_id": (str(m.reference_product_id) if m.reference_product_id else None),
                    }
                    for m in line.near_matches
                ],
            }
            for line in result.lines
        ],
    }


class TriageReceiptImportHandler:
    """Permission-gated on-demand re-run of receipt line AI assist (does not mutate import state)."""

    def __init__(
        self,
        *,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        decision_model: DecisionModelPort,
        feedback: ListReceiptAiAssistFeedbackHandler | None = None,
    ) -> None:
        self._imports = imports
        self._authorizer = authorizer
        self._decision_model = decision_model
        self._feedback = feedback

    def _load_feedback_hints(
        self,
        *,
        context: AuthContext,
        receipt_import_id: UUID,
    ) -> tuple[PriorFeedbackHint, ...]:
        """Load store-and-review votes so the next Kev/rules pass can condition on them."""
        if self._feedback is None:
            return ()
        items = self._feedback.handle(context=context, receipt_import_id=receipt_import_id)
        # Prefer current user's newest vote, else newest vote per line (list: line, updated_at desc).
        mine: dict[int, PriorFeedbackHint] = {}
        any_user: dict[int, PriorFeedbackHint] = {}
        for item in items:
            hint = PriorFeedbackHint(
                line_index=item.line_index,
                raw_text=item.raw_text,
                vote=item.vote,
                reason=item.reason,
                kind_shown=item.kind_shown,
                chosen_catalog_name=item.chosen_catalog_name,
            )
            if item.line_index not in any_user:
                any_user[item.line_index] = hint
            if item.created_by_user_id == context.user_id and item.line_index not in mine:
                mine[item.line_index] = hint
        merged = {**any_user, **mine}
        return tuple(merged[idx] for idx in sorted(merged))

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> ReceiptAiAssistResult:
        """Run Kev-0.8B line triage or deterministic fallback when Kev is unavailable."""
        import_row = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=import_row.destination_site_id)),
            RECEIPTS_WRITE,
        )
        if import_row.state != STATE_NEEDS_REVIEW:
            raise ReceiptImportStateConflictError(details={"state": import_row.state})

        raw_lines = import_row.extraction.lines if import_row.extraction is not None else ()
        extracted = tuple(
            ReceiptLineInput(line_index=row.line_index, page_number=row.page_number, raw_text=row.raw_text)
            for row in raw_lines
        )
        candidates = load_receipt_assist_candidates(
            self._imports,
            tenant_id=context.tenant_id,
            supplier_id=import_row.supplier_id,
        )
        result = evaluate_receipt_ai_assist(
            decision_model=self._decision_model,
            receipt_import_id=receipt_import_id,
            extracted_lines=extracted,
            candidates=candidates,
            feedback_hints=self._load_feedback_hints(context=context, receipt_import_id=receipt_import_id),
            intake_context=import_row.intake_context,
        )
        # Persist so the next GET import / UI refresh shows hints that conditioned this run.
        self._imports.update_ai_assist(
            tenant_id=context.tenant_id,
            receipt_import_id=receipt_import_id,
            ai_assist=serialize_receipt_ai_assist(result),
        )
        return result


def ai_assist_mapping(value: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Normalize a stored JSONB assist payload for API responses."""
    if value is None:
        return None
    return dict(value)
