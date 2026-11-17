"""Phase 2 use case: permission-gated on-demand Receipt Intelligence AI line assist."""

from __future__ import annotations

import time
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
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import RECEIPTS_INTAKE
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import STATE_NEEDS_REVIEW
from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    ReceiptAiAssistResult,
    ReceiptCandidateInput,
    ReceiptLineInput,
    build_receipt_line_triage_questions,
    deterministic_receipt_line_fallback,
    synthesize_receipt_kev_triage,
)


class TriageReceiptImportHandler:
    """Classify extracted PDF lines for a ``needs_review`` receipt import without mutating state."""

    def __init__(
        self,
        *,
        imports: ReceiptImportRepository,
        authorizer: AuthorizeSiteScopedActionHandler,
        decision_model: DecisionModelPort,
    ) -> None:
        self._imports = imports
        self._authorizer = authorizer
        self._decision_model = decision_model

    @staticmethod
    def _empty_result(*, receipt_import_id: UUID, started: float) -> ReceiptAiAssistResult:
        """Build an empty non-degraded result when a receipt has no extracted lines."""
        return ReceiptAiAssistResult(
            receipt_import_id=receipt_import_id,
            source="deterministic_fallback",
            degraded=False,
            degraded_reason=None,
            lines_evaluated=0,
            lines=(),
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    def _evaluate_lines(
        self,
        *,
        receipt_import_id: UUID,
        lines: tuple[ReceiptLineInput, ...],
        candidates: tuple[ReceiptCandidateInput, ...],
        started: float,
    ) -> ReceiptAiAssistResult:
        """Evaluate bounded receipt lines via Kev-0.8B and append fallback overflow lines."""
        state, raw_questions, ordinals = build_receipt_line_triage_questions(
            lines=lines,
            candidates=candidates,
        )
        port_questions: dict[str, SystemOneQuestion] = {
            key: (
                ChoiceQuestion(instructions=spec["instructions"], criteria=spec["criteria"])
                if spec["type"] == "choice"
                else NoulQuestion(instructions=spec["instructions"])
            )
            for key, spec in raw_questions.items()
        }
        response = self._decision_model.evaluate(state=state, questions=port_questions)
        if response is None:
            fallback = deterministic_receipt_line_fallback(
                receipt_import_id=receipt_import_id,
                lines=lines,
                candidates=candidates,
                degraded_reason="kev_unavailable",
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
            candidate_ordinals_by_line=ordinals,
            choice_answers={
                k: (ans.choice, ans.confidence) for k, ans in response.answers.items() if isinstance(ans, ChoiceAnswer)
            },
            noul_answers={k: ans.noul for k, ans in response.answers.items() if isinstance(ans, NoulAnswer)},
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
                ).lines,
            )
        return ReceiptAiAssistResult(
            receipt_import_id=synthesized.receipt_import_id,
            source=synthesized.source,
            degraded=synthesized.degraded,
            degraded_reason=synthesized.degraded_reason,
            lines_evaluated=len(all_suggestions),
            lines=all_suggestions,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    def handle(self, *, context: AuthContext, receipt_import_id: UUID) -> ReceiptAiAssistResult:
        """Run Kev-0.8B line triage or deterministic fallback when Kev is unavailable."""
        started = time.monotonic()
        import_row = self._imports.get(tenant_id=context.tenant_id, receipt_import_id=receipt_import_id)
        self._authorizer.assert_ledger_write(
            context,
            AuthorizeSiteActionCommand(location=LocationScopeRef(site_id=import_row.destination_site_id)),
            RECEIPTS_INTAKE,
        )
        if import_row.state != STATE_NEEDS_REVIEW:
            raise ReceiptImportStateConflictError(details={"state": import_row.state})

        raw_lines = import_row.extraction.lines if import_row.extraction is not None else ()
        lines = tuple(
            ReceiptLineInput(line_index=row.line_index, page_number=row.page_number, raw_text=row.raw_text)
            for row in raw_lines
        )
        candidates = tuple(
            ReceiptCandidateInput(item_id=item_id, name=name, base_uom=base_uom)
            for item_id, name, base_uom in self._imports.list_active_supplier_items(
                tenant_id=context.tenant_id,
                supplier_id=import_row.supplier_id,
            )
        )
        if not lines:
            return self._empty_result(receipt_import_id=receipt_import_id, started=started)
        return self._evaluate_lines(
            receipt_import_id=receipt_import_id,
            lines=lines,
            candidates=candidates,
            started=started,
        )
