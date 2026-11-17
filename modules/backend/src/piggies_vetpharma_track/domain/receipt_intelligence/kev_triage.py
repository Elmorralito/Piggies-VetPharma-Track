"""Pure domain Kev-0.8B triage & deterministic fallback for Receipt Intelligence (DEC-RI-4/5/6)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from rapidfuzz import fuzz

LineKind = Literal[
    "merchandise_item",
    "non_inventory_charge",
    "tax_or_retention",
    "discount",
    "noise",
]

_MAX_LINES = 25
_MAX_STATE_CHARS = 18000

_NON_INVENTORY_RE = re.compile(
    r"\b(flete|freight|shipping|env[ií]o|transporte|domicilio|acarreo|handling|delivery)\b",
    re.IGNORECASE,
)
_TAX_RE = re.compile(
    r"\b(iva|impuesto|tax|retefuente|reteica|reteiva|retenci[oó]n|withholding|subtotal\s+iva)\b",
    re.IGNORECASE,
)
_DISCOUNT_RE = re.compile(r"\b(descuento|discount|dto|rebaja|bonificaci[oó]n)\b", re.IGNORECASE)
_NOISE_RE = re.compile(
    r"^(total|subtotal|neto\s+a\s+pagar|p[aá]gina|page|cufe|nit|fecha|observaciones)\b",
    re.IGNORECASE,
)
_MEDICAL_COMPLIANCE_RE = re.compile(
    r"\b(vfd|veterinar|retiro|withdrawal|antibi[oó]tic|antimicrobial|vaccine|vacuna|"
    r"ivermectin|penicil|ceftiofur|amoxicillin|oxytetracyc|tylosin|florfenicol|"
    r"medicated|medicado|rx|receta)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ReceiptLineInput:
    """One extracted PDF line to classify."""

    line_index: int
    page_number: int
    raw_text: str


@dataclass(frozen=True, slots=True)
class ReceiptCandidateInput:
    """Active supplier catalog candidate for line matching."""

    item_id: UUID
    name: str
    base_uom: str


@dataclass(frozen=True, slots=True)
class ReceiptLineTriageSuggestion:  # pylint: disable=too-many-instance-attributes
    """Advisory classification & candidate match for one receipt line (never auto-finalizes)."""

    line_index: int
    page_number: int
    raw_text: str
    kind: LineKind
    kind_confidence: Decimal
    suggested_item_id: UUID | None
    suggested_item_name: str | None
    match_confidence: Decimal
    requires_medical_compliance_review: bool
    medical_compliance_score: Decimal


@dataclass(frozen=True, slots=True)
class ReceiptAiAssistResult:
    """Full advisory output for ``POST /v1/procurement/receipt-imports/{id}/ai-assist``."""

    receipt_import_id: UUID
    source: str
    degraded: bool
    degraded_reason: str | None
    lines_evaluated: int
    lines: tuple[ReceiptLineTriageSuggestion, ...]
    latency_ms: int = 0


def rank_top_candidates(
    line_text: str,
    candidates: Sequence[ReceiptCandidateInput],
    *,
    top_k: int = 5,
) -> tuple[tuple[ReceiptCandidateInput, Decimal], ...]:
    """Score active supplier items against ``line_text`` using fuzzy token overlap."""
    if not line_text.strip() or not candidates:
        return ()
    scored: list[tuple[ReceiptCandidateInput, Decimal]] = []
    for candidate in candidates:
        score = Decimal(str(round(fuzz.token_set_ratio(line_text, candidate.name) / 100.0, 4)))
        scored.append((candidate, score))
    scored.sort(key=lambda pair: (-pair[1], pair[0].name))
    return tuple(scored[:top_k])


def build_receipt_line_triage_questions(
    *,
    lines: Sequence[ReceiptLineInput],
    candidates: Sequence[ReceiptCandidateInput],
) -> tuple[str, dict[str, dict[str, Any]], dict[int, dict[str, ReceiptCandidateInput]]]:
    """Build bounded <=6k-token state and per-line Kev questions (capped at 25 lines)."""
    capped_lines = tuple(lines[:_MAX_LINES])
    state_parts: list[str] = ["Extracted invoice lines for classification (DEC-RI-4/5):"]
    questions: dict[str, dict[str, Any]] = {}
    candidate_ordinals_by_line: dict[int, dict[str, ReceiptCandidateInput]] = {}

    for line in capped_lines:
        top = rank_top_candidates(line.raw_text, candidates, top_k=5)
        ordinal_map = {f"C{idx + 1}": cand for idx, (cand, _score) in enumerate(top)}
        candidate_ordinals_by_line[line.line_index] = ordinal_map

        cand_summary = (
            ", ".join(f"{ord_key}={cand.name} ({cand.base_uom})" for ord_key, cand in ordinal_map.items()) or "none"
        )
        state_parts.append(
            f"[L{line.line_index} p{line.page_number}] {line.raw_text[:180]} | candidates: {cand_summary}"
        )

        questions[f"line_{line.line_index}_kind"] = {
            "type": "choice",
            "instructions": f"Classify invoice line L{line.line_index}.",
            "criteria": {
                "merchandise_item": "Physical inventory product purchased for stock",
                "non_inventory_charge": "Freight, shipping, handling, or delivery fee (DEC-RI-4)",
                "tax_or_retention": "VAT, sales tax, or tax withholding row",
                "discount": "Line or invoice discount",
                "noise": "Header, footer, page number, or non-billable text",
            },
        }
        match_criteria = {
            ord_key: f"Matches supplier item {cand.name} ({cand.base_uom})" for ord_key, cand in ordinal_map.items()
        }
        match_criteria["unmatched"] = "No listed supplier catalog candidate matches this line"
        questions[f"line_{line.line_index}_catalog_match"] = {
            "type": "choice",
            "instructions": f"Pick best catalog candidate for line L{line.line_index}.",
            "criteria": match_criteria,
        }
        questions[f"line_{line.line_index}_requires_medical_compliance_review"] = {
            "type": "noul",
            "instructions": (
                f"Does line L{line.line_index} reference a veterinary drug, VFD item, vaccine, or withdrawal-day "
                "product requiring DEC-RI-5 human compliance review?"
            ),
        }

    state = "\n".join(state_parts)[:_MAX_STATE_CHARS]
    return state, questions, candidate_ordinals_by_line


_VALID_LINE_KINDS = frozenset({"merchandise_item", "non_inventory_charge", "tax_or_retention", "discount", "noise"})


def _suggestion_from_kev_line(
    line: ReceiptLineInput,
    *,
    ordinal_map: Mapping[str, ReceiptCandidateInput],
    choice_answers: Mapping[str, tuple[str, Decimal]],
    noul_answers: Mapping[str, Decimal],
) -> ReceiptLineTriageSuggestion:
    """Build one receipt line suggestion from Kev choice and noul predictions."""
    kind_raw, kind_conf = choice_answers.get(f"line_{line.line_index}_kind", ("merchandise_item", Decimal("0.5000")))
    kind: LineKind = kind_raw if kind_raw in _VALID_LINE_KINDS else "merchandise_item"  # type: ignore[assignment]
    match_choice, match_conf = choice_answers.get(
        f"line_{line.line_index}_catalog_match",
        ("unmatched", Decimal("0.0000")),
    )
    matched_cand = ordinal_map.get(match_choice) if match_choice != "unmatched" else None
    default_med = Decimal("0.8500") if _MEDICAL_COMPLIANCE_RE.search(line.raw_text) else Decimal("0.0500")
    med_score = noul_answers.get(
        f"line_{line.line_index}_requires_medical_compliance_review",
        default_med,
    ).quantize(Decimal("0.0001"))

    return ReceiptLineTriageSuggestion(
        line_index=line.line_index,
        page_number=line.page_number,
        raw_text=line.raw_text,
        kind=kind,
        kind_confidence=kind_conf.quantize(Decimal("0.0001")),
        suggested_item_id=matched_cand.item_id if matched_cand is not None else None,
        suggested_item_name=matched_cand.name if matched_cand is not None else None,
        match_confidence=match_conf.quantize(Decimal("0.0001")),
        requires_medical_compliance_review=med_score >= Decimal("0.50"),
        medical_compliance_score=med_score,
    )


def synthesize_receipt_kev_triage(
    *,
    receipt_import_id: UUID,
    lines: Sequence[ReceiptLineInput],
    candidate_ordinals_by_line: Mapping[int, Mapping[str, ReceiptCandidateInput]],
    choice_answers: Mapping[str, tuple[str, Decimal]],
    noul_answers: Mapping[str, Decimal],
) -> ReceiptAiAssistResult:
    """Translate Kev System One answers into advisory ``ReceiptAiAssistResult``."""
    suggestions = tuple(
        _suggestion_from_kev_line(
            line,
            ordinal_map=candidate_ordinals_by_line.get(line.line_index, {}),
            choice_answers=choice_answers,
            noul_answers=noul_answers,
        )
        for line in lines[:_MAX_LINES]
    )

    return ReceiptAiAssistResult(
        receipt_import_id=receipt_import_id,
        source="kev-0.8b",
        degraded=False,
        degraded_reason=None,
        lines_evaluated=len(suggestions),
        lines=suggestions,
    )


def deterministic_receipt_line_fallback(
    *,
    receipt_import_id: UUID,
    lines: Sequence[ReceiptLineInput],
    candidates: Sequence[ReceiptCandidateInput],
    degraded_reason: str = "kev_unavailable",
) -> ReceiptAiAssistResult:
    """Rule-based fallback when Kev-0.8B is unconfigured or unreachable."""
    suggestions: list[ReceiptLineTriageSuggestion] = []

    for line in lines:
        text = line.raw_text.strip()
        if _TAX_RE.search(text):
            kind: LineKind = "tax_or_retention"
            kind_conf = Decimal("0.8500")
        elif _NON_INVENTORY_RE.search(text):
            kind = "non_inventory_charge"
            kind_conf = Decimal("0.8500")
        elif _DISCOUNT_RE.search(text):
            kind = "discount"
            kind_conf = Decimal("0.8000")
        elif not text or _NOISE_RE.search(text):
            kind = "noise"
            kind_conf = Decimal("0.7500")
        else:
            kind = "merchandise_item"
            kind_conf = Decimal("0.7000")

        suggested_id: UUID | None = None
        suggested_name: str | None = None
        match_conf = Decimal("0.0000")
        if kind == "merchandise_item":
            top = rank_top_candidates(text, candidates, top_k=1)
            if top and top[0][1] >= Decimal("0.7200"):
                suggested_id = top[0][0].item_id
                suggested_name = top[0][0].name
                match_conf = top[0][1]

        med_match = bool(_MEDICAL_COMPLIANCE_RE.search(text))
        med_score = Decimal("0.8500") if med_match else Decimal("0.0500")

        suggestions.append(
            ReceiptLineTriageSuggestion(
                line_index=line.line_index,
                page_number=line.page_number,
                raw_text=line.raw_text,
                kind=kind,
                kind_confidence=kind_conf,
                suggested_item_id=suggested_id,
                suggested_item_name=suggested_name,
                match_confidence=match_conf,
                requires_medical_compliance_review=med_match,
                medical_compliance_score=med_score,
            )
        )

    return ReceiptAiAssistResult(
        receipt_import_id=receipt_import_id,
        source="deterministic_fallback",
        degraded=True,
        degraded_reason=degraded_reason,
        lines_evaluated=len(suggestions),
        lines=tuple(suggestions),
    )
