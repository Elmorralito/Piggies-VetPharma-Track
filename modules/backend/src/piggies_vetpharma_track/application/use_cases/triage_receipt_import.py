"""Receipt Intelligence AI line assist — on-demand and during extraction."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from decimal import Decimal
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
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import (
    STATE_NEEDS_REVIEW,
    STATE_PENDING_APPROVAL,
)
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


# Lab Kev on a few CPU threads is ~2–3.5s/question. Large batches time out at
# KEV_TIMEOUT_SECONDS (45) and degrade receipts to fallback. Batch 2 lines at a time
# (~6–8 questions ≈ 12–20s on lab hardware), with a 1-line retry if a batch times out.
_KEV_LINE_BATCH_SIZE = 2


def _decision_failure_reason(decision_model: DecisionModelPort) -> str:
    reason = getattr(decision_model, "last_failure_reason", None)
    return str(reason) if isinstance(reason, str) and reason else "kev_unavailable"


def _line_indices_from_question_key(key: str) -> int | None:
    """Parse ``line_{n}_…`` question keys; return None when the key is not line-scoped."""
    if not key.startswith("line_"):
        return None
    parts = key.split("_", 2)
    if len(parts) < 3:
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


def _batched_line_indices(lines: Sequence[ReceiptLineInput], *, batch_size: int) -> list[tuple[int, ...]]:
    """Group triage line indexes into fixed-size batches (preserves input order)."""
    indexes = [line.line_index for line in lines]
    return [tuple(indexes[i : i + batch_size]) for i in range(0, len(indexes), batch_size)]


def _questions_for_lines(
    port_questions: Mapping[str, SystemOneQuestion],
    line_ids: set[int],
) -> dict[str, SystemOneQuestion]:
    return {
        key: question
        for key, question in port_questions.items()
        if (idx := _line_indices_from_question_key(key)) is not None and idx in line_ids
    }


def _evaluate_batched_questions(
    *,
    decision_model: DecisionModelPort,
    state: str,
    lines: Sequence[ReceiptLineInput],
    port_questions: Mapping[str, SystemOneQuestion],
) -> tuple[
    dict[str, tuple[str, Decimal]],
    dict[str, Decimal],
    set[int],
    bool,
    str | None,
]:
    """Query Kev in line batches, retrying timed-out multi-line batches one line at a time."""
    choice_answers: dict[str, tuple[str, Decimal]] = {}
    noul_answers: dict[str, Decimal] = {}
    answered_line_indexes: set[int] = set()
    any_kev = False
    last_failure: str | None = None

    def _collect(response: Any) -> None:
        nonlocal any_kev
        any_kev = True
        for key, ans in response.answers.items():
            idx = _line_indices_from_question_key(key)
            if idx is not None:
                answered_line_indexes.add(idx)
            if isinstance(ans, ChoiceAnswer):
                choice_answers[key] = (ans.choice, ans.confidence)
            elif isinstance(ans, NoulAnswer):
                noul_answers[key] = ans.noul

    for batch_indexes in _batched_line_indices(lines, batch_size=_KEV_LINE_BATCH_SIZE):
        batch_questions = _questions_for_lines(port_questions, set(batch_indexes))
        if not batch_questions:
            continue
        response = decision_model.evaluate(state=state, questions=batch_questions)
        if response is not None:
            _collect(response)
            continue
        last_failure = _decision_failure_reason(decision_model)
        if last_failure in {"kev_unconfigured", "kev_conn_error", "kev_circuit_open"} or last_failure.startswith(
            "kev_http_5"
        ):
            break
        if last_failure == "kev_timeout" and len(batch_indexes) > 1:
            for single_idx in batch_indexes:
                single_questions = _questions_for_lines(batch_questions, {single_idx})
                if not single_questions:
                    continue
                response = decision_model.evaluate(state=state, questions=single_questions)
                if response is not None:
                    _collect(response)
                else:
                    last_failure = _decision_failure_reason(decision_model)
                    if last_failure == "kev_circuit_open":
                        break
    return choice_answers, noul_answers, answered_line_indexes, any_kev, last_failure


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

    Kev System One is called in line batches (not one giant question map) so lab CPU
    latency stays inside ``KEV_TIMEOUT_SECONDS`` and does not trip the circuit breaker.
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
    choice_answers, noul_answers, answered_line_indexes, any_kev, last_failure = _evaluate_batched_questions(
        decision_model=decision_model,
        state=state,
        lines=lines,
        port_questions=port_questions,
    )

    if not any_kev:
        fallback = deterministic_receipt_line_fallback(
            receipt_import_id=receipt_import_id,
            lines=lines,
            candidates=candidates,
            degraded_reason=last_failure or _decision_failure_reason(decision_model),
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

    kev_lines = tuple(line for line in lines if line.line_index in answered_line_indexes)
    missed_lines = tuple(line for line in lines if line.line_index not in answered_line_indexes)
    synthesized = synthesize_receipt_kev_triage(
        receipt_import_id=receipt_import_id,
        lines=kev_lines,
        candidates=candidates,
        candidate_ordinals_by_line=ordinals,
        choice_answers=choice_answers,
        noul_answers=noul_answers,
        intake_context=intake_context,
        feedback_hints=feedback_hints,
    )
    suggestion_by_index = {row.line_index: row for row in synthesized.lines}
    partial_reason = last_failure or "kev_batch_timeout"
    if missed_lines:
        for row in deterministic_receipt_line_fallback(
            receipt_import_id=receipt_import_id,
            lines=missed_lines,
            candidates=candidates,
            degraded_reason=partial_reason,
            feedback_hints=feedback_hints,
            intake_context=intake_context,
        ).lines:
            suggestion_by_index[row.line_index] = row
    # Preserve triage line order; re-dedupe so catalog claims stay unique across batches.
    all_suggestions = dedupe_assist_catalog_claims(
        tuple(suggestion_by_index[line.line_index] for line in lines if line.line_index in suggestion_by_index)
    )
    degraded = synthesized.degraded or bool(missed_lines)
    degraded_reason = partial_reason if missed_lines else synthesized.degraded_reason
    return ReceiptAiAssistResult(
        receipt_import_id=synthesized.receipt_import_id,
        source=synthesized.source if not missed_lines else "kev-0.8b+deterministic",
        degraded=degraded,
        degraded_reason=degraded_reason,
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
        if import_row.state not in {STATE_NEEDS_REVIEW, STATE_PENDING_APPROVAL}:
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
        # Explicit operator retry should probe Kev immediately rather than bouncing off a stale circuit.
        reset_circuit = getattr(self._decision_model, "reset_circuit", None)
        if callable(reset_circuit):
            reset_circuit()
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
