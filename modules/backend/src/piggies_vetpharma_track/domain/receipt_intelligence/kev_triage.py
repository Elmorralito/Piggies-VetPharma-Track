"""Pure domain Kev-0.8B triage & deterministic fallback for Receipt Intelligence (DEC-RI-4/5/6)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from rapidfuzz import fuzz

from piggies_vetpharma_track.domain.receipt_intelligence.boilerplate import (
    has_product_signal,
    is_receipt_boilerplate_line,
)
from piggies_vetpharma_track.domain.receipt_intelligence.feed_presentation import (
    has_feed_product_signal,
    parse_feed_presentation,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    parse_merchandise,
    strip_column_header_prefix,
)
from piggies_vetpharma_track.domain.receipt_intelligence.tax_column import is_tax_column_product, tax_column_instruction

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
# Leading freight/shipping labels stay charges even when bulk UoM words (granel/tolva) appear.
_LEADING_NON_INVENTORY_RE = re.compile(
    r"^\s*(?:flete|freight|shipping|env[ií]o|transporte|domicilio|acarreo|handling|delivery)\b",
    re.IGNORECASE,
)
_TAX_RE = re.compile(
    r"\b(iva|impuesto|tax|retefuente|reteica|reteiva|retenci[oó]n|withholding|subtotal\s+iva)\b",
    re.IGNORECASE,
)
_DISCOUNT_RE = re.compile(
    r"\b(descuento|discount|dto|rebaja|bonificaci[oó]n)\b|^\s*desc\s*%",
    re.IGNORECASE,
)
# Weak street-abbrev hits only — strong boilerplate lives in ``is_receipt_boilerplate_line``.
_ADDRESS_NOISE_RE = re.compile(
    r"\b(carrera|calle|avenida|diagonal|transversal|barrio|municipio|ciudad|departamento)\b|"
    r"\b(?:cll|cra|cr|av|cl)\.?\s*\d|"
    r"\b(no\.?|n[°º]|#)\s*\d",
    re.IGNORECASE,
)
_MEDICAL_COMPLIANCE_RE = re.compile(
    r"\b(vfd|veterinar|retiro|withdrawal|antibi[oó]tic|antimicrobial|vaccine|vacuna|"
    r"ivermectin|penicil|ceftiofur|amoxicillin|oxytetracyc|tylosin|florfenicol|"
    r"medicated|medicado|rx|receta)\b",
    re.IGNORECASE,
)
# Dense OCR merchandise rows: supplier SKU + qty/price tokens + unit/pack wording.
_SKU_CODE_RE = re.compile(r"(?<!\d)\d{1,3}(?:-\d{1,3}){2,}-\d+\b")
_PRODUCT_UNIT_RE = re.compile(
    r"\b(unidad|und\.?|u\.?m\.?|fco|frasco|blla|bolsa|caja|tablet(?:as?)?|tab|"
    r"dosis|amp|gal[oó]n|par|kit|blister|jarabe|iny|"
    r"bto|btos|bulto(?:s)?|saco(?:s)?|ton(?:elada(?:s)?)?|tm|mt|granel|tolva)\b|"
    # ``sobre`` alone matches legal Spanish ("sobre protección…"); require pack size.
    r"\bsobre(?:s)?\s*x?\s*\d|"
    r"(?<![A-Za-z])(?:kg|kgs|g|gr|mg|lb|lbs|lts?|lt|m3|ml)(?![A-Za-z])",
    re.IGNORECASE,
)
_QTY_PRICE_RUN_RE = re.compile(r"(?:\d+[.,]\d{2,3}|\b\d+\b)(?:\s+(?:\d+[.,]\d{2,3}|\d+)){2,}")


@dataclass(frozen=True, slots=True)
class ReceiptLineInput:
    """One extracted PDF line to classify."""

    line_index: int
    page_number: int
    raw_text: str
    parser_miss: bool = False


@dataclass(frozen=True, slots=True)
class PriorFeedbackHint:
    """Store-and-review vote re-injected into the next Kev state (advisory only).

    Feedback never writes Kev weights. On the next assist run it is serialized into
    System One ``state`` / kind instructions so the classifier can condition on it.
    Human Similar/Link picks set ``chosen_catalog_name`` (reason ``catalog_linked``).
    """

    line_index: int
    raw_text: str
    vote: str
    reason: str | None
    kind_shown: str
    chosen_catalog_name: str | None = None


@dataclass(frozen=True, slots=True)
class ReceiptCandidateInput:
    """Catalog candidate for line matching (supplier SKU and/or org reference product)."""

    name: str
    base_uom: str
    item_id: UUID | None = None
    reference_product_id: UUID | None = None
    item_class: str = "supply"
    sack_weight: Decimal | None = None


@dataclass(frozen=True, slots=True)
class CatalogNearMatch:
    """Fuzzy catalog neighbor for an OCR/merchandise line (advisory only)."""

    name: str
    score: Decimal
    item_id: UUID | None = None
    reference_product_id: UUID | None = None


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
    parser_miss: bool = False
    pending_new_product: bool = False
    near_matches: tuple[CatalogNearMatch, ...] = ()
    suggested_reference_product_id: UUID | None = None
    suggested_item_class: str | None = None
    suggested_uom: str | None = None
    suggested_sack_weight: Decimal | None = None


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


_RESCUE_CATALOG_MIN = Decimal("0.5500")
_RESCUE_CATALOG_NAME_ONLY_MIN = Decimal("0.4800")
# Advisory Similar chips: drop weak token-set noise (shared X/KG/ML packing tokens).
_NEAR_MATCH_MIN = Decimal("0.5000")
_NEAR_MATCH_PROMOTE_MIN = Decimal("0.7200")
_PRODUCT_ALPHA_RE = re.compile(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}")
_PRODUCT_NAME_HINT_RE = re.compile(
    r"\b(alcohol|vitamina|vacuna|amoxicil|ivermect|penicil|porcilis|butazin|"
    r"suero|antib|desinfect|mineral|concentrad|balancead|prem[ií]x|premezcla|granulad|"
    r"salvado|afrecho|mogolla|pienso|preiniciador|iniciador|precebo|lech[oó]n|"
    r"levante|crecimiento|engorde|ceba|finalizador|gestaci[oó]n|lactancia|maternidad|"
    r"ma[ií]z|sorgo|soya|torta|harina|melaza|n[uú]cleo|iny|fco|frasco|blla|dosis|jarabe|"
    r"antiparas|desparasit|bulto|saco|cat[eé]ter|chapeta|jeringa|polimeve|piggyfast|"
    r"liptosa|zuprevo|circumvent|dipirina|guante|manga)\b",
    re.IGNORECASE,
)


def rank_top_candidates(
    line_text: str,
    candidates: Sequence[ReceiptCandidateInput],
    *,
    top_k: int = 5,
    intake_context: str = "general",
) -> tuple[tuple[ReceiptCandidateInput, Decimal], ...]:
    """Score active supplier items against ``line_text`` using fuzzy token overlap."""
    if not line_text.strip() or not candidates:
        return ()
    prefer_feed = intake_context == "feed_mill" or has_feed_product_signal(line_text)
    feed_parse = parse_feed_presentation(line_text) if prefer_feed else None
    scored: list[tuple[ReceiptCandidateInput, Decimal]] = []
    for candidate in candidates:
        raw_score = fuzz.token_set_ratio(line_text, candidate.name) / 100.0
        if prefer_feed and candidate.item_class == "feed_ingredient":
            raw_score = min(1.0, raw_score + 0.08)
            if (
                feed_parse is not None
                and feed_parse.unit_weight is not None
                and candidate.sack_weight is not None
                and candidate.sack_weight == feed_parse.unit_weight
            ):
                raw_score = min(1.0, raw_score + 0.04)
        score = Decimal(str(round(raw_score, 4)))
        scored.append((candidate, score))
    scored.sort(key=lambda pair: (-pair[1], pair[0].name))
    return tuple(scored[:top_k])


def _has_strong_product_shape(text: str) -> bool:
    """SKU / pack-unit / qty-price shape that outweighs weak address abbrev hits."""
    if not _PRODUCT_ALPHA_RE.search(text):
        return False
    if _SKU_CODE_RE.search(text):
        return True
    if _PRODUCT_UNIT_RE.search(text) and re.search(r"\d", text):
        return True
    return bool(_QTY_PRICE_RUN_RE.search(text))


def _is_charge_or_tax_line(text: str) -> bool:
    """True for freight / tax / discount rows (billable non-merchandise); not a percent-column product row."""
    if is_tax_column_product(text):
        return False
    return bool(_TAX_RE.search(text) or _NON_INVENTORY_RE.search(text) or _DISCOUNT_RE.search(text))


def _looks_like_name_only_product(text: str) -> bool:
    """Multi-word product name without qty/SKU (still worth triage / catalog rescue)."""
    stripped = text.strip()
    if len(stripped) < 8 or _is_structural_noise(stripped):
        return False
    # Do not reject names that merely mention IVA; reject pure tax/freight labels only.
    if _is_charge_or_tax_line(stripped) and len(_PRODUCT_ALPHA_RE.findall(stripped)) < 2:
        return False
    words = _PRODUCT_ALPHA_RE.findall(stripped)
    if len(words) < 2:
        return False
    return bool(
        _PRODUCT_NAME_HINT_RE.search(stripped) or _PRODUCT_UNIT_RE.search(stripped) or has_product_signal(stripped)
    )


def _looks_like_product_line(text: str) -> bool:
    """Heuristic for OCR rows that may be merchandise the tabular parser missed.

    Requires a product-ish shape (SKU, pack/unit wording, qty/price run, or a
    multi-word name with product hints). Header phones, invoice numbers, and
    legal-name+NIT rows must not pass just because they contain letters and digits.
    Embedded ``(IVA 19%)`` on a product name must not force a non-product result.
    """
    stripped = text.strip()
    if len(stripped) < 8:
        return False
    if _is_structural_noise(stripped):
        return False
    # Pure freight / tax / discount labels (no product body) stay non-merchandise.
    return _has_strong_product_shape(stripped) or _looks_like_name_only_product(stripped)


def _should_rescue_ocr_line(
    text: str,
    *,
    candidates: Sequence[ReceiptCandidateInput],
) -> bool:
    """True when an OCR line is worth Kev triage despite missing ``parse_merchandise``."""
    if _is_structural_noise(text) or _is_charge_or_tax_line(text):
        return False
    if _looks_like_product_line(text):
        return True
    # Catalog fuzzy rescue must not promote phone/city/legal OCR into merchandise.
    if not candidates or is_receipt_boilerplate_line(text):
        return False
    top = rank_top_candidates(text, candidates, top_k=1)
    if not top:
        return False
    threshold = _RESCUE_CATALOG_NAME_ONLY_MIN if len(_PRODUCT_ALPHA_RE.findall(text)) >= 2 else _RESCUE_CATALOG_MIN
    return top[0][1] >= threshold


def select_receipt_lines_for_triage(
    lines: Sequence[ReceiptLineInput],
    *,
    candidates: Sequence[ReceiptCandidateInput] = (),
) -> tuple[ReceiptLineInput, ...]:
    """Prefer ``parse_merchandise`` rows, then rescue OCR lines via catalog/product heuristics.

    Kev acts as an extraction enhancer: merchandise-parser hits come first; remaining OCR
    rows that look like products or closely match the supplier catalog are appended
    (``parser_miss=True``) so pending / near-catalog items are not dropped. Cap remains
    ``_MAX_LINES``. Noise (address/bank/contact/invoice/party headers) is never rescued.
    """
    if not lines:
        return ()
    merchandise = parse_merchandise(tuple((row.page_number, row.line_index, row.raw_text) for row in lines))
    parsed_indexes = {row.line_index for row in merchandise}
    parsed_names = {_normalize_feedback_text(row.description) for row in merchandise if row.description}
    selected: list[ReceiptLineInput] = [
        ReceiptLineInput(
            line_index=row.line_index,
            page_number=row.page_number,
            raw_text=row.description or row.raw_text,
            parser_miss=False,
        )
        for row in merchandise
    ]
    for row in lines:
        if row.line_index in parsed_indexes:
            continue
        if _is_structural_noise(row.raw_text):
            continue
        if not _should_rescue_ocr_line(row.raw_text, candidates=candidates):
            continue
        cleaned = strip_column_header_prefix(row.raw_text.strip())
        cleaned_key = _normalize_feedback_text(cleaned)
        # Ivanagro puts the name on the row above ``CANT:`` — do not rescue that
        # name again once parse_merchandise already emitted it.
        if cleaned_key and any(
            cleaned_key == name or cleaned_key in name or name in cleaned_key for name in parsed_names
        ):
            continue
        selected.append(
            ReceiptLineInput(
                line_index=row.line_index,
                page_number=row.page_number,
                raw_text=cleaned,
                parser_miss=True,
            )
        )
    if selected:
        return tuple(selected[:_MAX_LINES])
    # Nothing parseable or rescueable — do not dump numeric crumbs / leftovers into Kev.
    return ()


def _feed_hints_for_suggestion(
    text: str,
    *,
    kind: LineKind,
    intake_context: str,
) -> tuple[str | None, str | None, Decimal | None]:
    if kind != "merchandise_item":
        return None, None, None
    parsed = parse_feed_presentation(text)
    if intake_context != "feed_mill" and not parsed.feed_signal and parsed.package_kind == "unknown":
        return None, None, None
    item_class = "feed_ingredient" if (intake_context == "feed_mill" or parsed.feed_signal) else None
    return item_class, parsed.uom_code, parsed.unit_weight


def enrich_line_suggestion(  # pylint: disable=too-many-locals
    suggestion: ReceiptLineTriageSuggestion,
    *,
    candidates: Sequence[ReceiptCandidateInput],
    parser_miss: bool,
    intake_context: str = "general",
) -> ReceiptLineTriageSuggestion:
    """Attach top catalog neighbors and pending-new flags without changing classification."""
    # Boilerplate must never surface catalog near-matches (phone/city → FLUMEG, etc.).
    if suggestion.kind == "noise" or is_receipt_boilerplate_line(suggestion.raw_text):
        return ReceiptLineTriageSuggestion(
            line_index=suggestion.line_index,
            page_number=suggestion.page_number,
            raw_text=suggestion.raw_text,
            kind="noise" if is_receipt_boilerplate_line(suggestion.raw_text) else suggestion.kind,
            kind_confidence=suggestion.kind_confidence,
            suggested_item_id=None,
            suggested_item_name=None,
            match_confidence=Decimal("0.0000"),
            requires_medical_compliance_review=False,
            medical_compliance_score=Decimal("0.0000"),
            parser_miss=parser_miss,
            pending_new_product=False,
            near_matches=(),
        )
    top = rank_top_candidates(
        suggestion.raw_text,
        candidates,
        top_k=8,
        intake_context=intake_context,
    )
    # Pending-new only when merchandise has neither a supplier SKU nor an org product hint.
    suggested_id = suggestion.suggested_item_id
    suggested_name = suggestion.suggested_item_name
    match_conf = suggestion.match_confidence
    suggested_ref = suggestion.suggested_reference_product_id
    pending = suggestion.kind == "merchandise_item" and suggested_id is None and suggested_ref is None
    # If rules/Kev left unmatched but a strong catalog neighbor exists, surface it as suggestion.
    if pending and top and top[0][1] >= _NEAR_MATCH_PROMOTE_MIN:
        suggested_id = top[0][0].item_id
        suggested_name = top[0][0].name
        match_conf = top[0][1]
        suggested_ref = top[0][0].reference_product_id
        pending = False
    elif suggested_id is not None and suggested_ref is None:
        for cand in candidates:
            if cand.item_id is not None and cand.item_id == suggested_id:
                suggested_ref = cand.reference_product_id
                break
    elif suggested_ref is None and suggested_name is not None and suggested_name.strip():
        target = suggested_name.strip().casefold()
        for cand in candidates:
            if cand.name.strip().casefold() == target and cand.reference_product_id is not None:
                suggested_ref = cand.reference_product_id
                if suggested_id is None:
                    suggested_id = cand.item_id
                pending = False
                break
    near = _advisory_near_matches(
        top,
        min_score=_NEAR_MATCH_MIN,
        exclude_item_id=suggested_id,
        exclude_reference_product_id=suggested_ref,
        limit=3,
    )
    suggested_class, suggested_uom, suggested_sack_wt = _feed_hints_for_suggestion(
        suggestion.raw_text,
        kind=suggestion.kind,
        intake_context=intake_context,
    )
    return ReceiptLineTriageSuggestion(
        line_index=suggestion.line_index,
        page_number=suggestion.page_number,
        raw_text=suggestion.raw_text,
        kind=suggestion.kind,
        kind_confidence=suggestion.kind_confidence,
        suggested_item_id=suggested_id,
        suggested_item_name=suggested_name,
        match_confidence=match_conf,
        requires_medical_compliance_review=suggestion.requires_medical_compliance_review,
        medical_compliance_score=suggestion.medical_compliance_score,
        parser_miss=parser_miss,
        pending_new_product=pending,
        near_matches=near,
        suggested_reference_product_id=suggested_ref,
        suggested_item_class=suggestion.suggested_item_class or suggested_class,
        suggested_uom=suggestion.suggested_uom or suggested_uom,
        suggested_sack_weight=suggestion.suggested_sack_weight or suggested_sack_wt,
    )


def _advisory_near_matches(
    ranked: Sequence[tuple[ReceiptCandidateInput, Decimal]],
    *,
    min_score: Decimal,
    exclude_item_id: UUID | None,
    exclude_reference_product_id: UUID | None = None,
    limit: int = 3,
) -> tuple[CatalogNearMatch, ...]:
    """Keep meaningful Similar chips: score floor, no primary-suggestion echo, product dedupe."""
    seen_keys: set[str] = set()
    out: list[CatalogNearMatch] = []
    for cand, score in ranked:
        if score < min_score:
            continue
        if exclude_item_id is not None and cand.item_id is not None and cand.item_id == exclude_item_id:
            continue
        if (
            exclude_reference_product_id is not None
            and cand.reference_product_id is not None
            and cand.reference_product_id == exclude_reference_product_id
        ):
            continue
        key = _catalog_identity_key(
            item_id=cand.item_id,
            reference_product_id=cand.reference_product_id,
            name=cand.name,
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        out.append(
            CatalogNearMatch(
                item_id=cand.item_id,
                name=cand.name,
                score=score,
                reference_product_id=cand.reference_product_id,
            )
        )
        if len(out) >= limit:
            break
    return tuple(out)


def _catalog_identity_key(
    *,
    item_id: UUID | None,
    reference_product_id: UUID | None,
    name: str | None,
) -> str:
    """Stable identity for cross-line catalog claim dedupe (ref > item > name)."""
    if reference_product_id is not None:
        return f"ref:{reference_product_id}"
    if item_id is not None:
        return f"item:{item_id}"
    return f"name:{(name or '').strip().casefold()}"


def apply_catalog_choice_hints(
    suggestions: Sequence[ReceiptLineTriageSuggestion],
    *,
    feedback_hints: Sequence[PriorFeedbackHint],
    candidates: Sequence[ReceiptCandidateInput],
) -> tuple[ReceiptLineTriageSuggestion, ...]:
    """Promote human Similar/Link picks onto the matching line (advisory, DEC-RI-6 safe)."""
    if not feedback_hints or not candidates:
        return tuple(suggestions)
    by_index = {h.line_index: h for h in feedback_hints if h.chosen_catalog_name and h.chosen_catalog_name.strip()}
    by_text = {
        _normalize_feedback_text(h.raw_text): h
        for h in feedback_hints
        if h.chosen_catalog_name and h.chosen_catalog_name.strip() and h.raw_text.strip()
    }
    if not by_index and not by_text:
        return tuple(suggestions)

    out: list[ReceiptLineTriageSuggestion] = []
    for suggestion in suggestions:
        hint = by_index.get(suggestion.line_index) or by_text.get(_normalize_feedback_text(suggestion.raw_text))
        if hint is None or not hint.chosen_catalog_name:
            out.append(suggestion)
            continue
        target = hint.chosen_catalog_name.strip().casefold()
        matched = next((c for c in candidates if c.name.strip().casefold() == target), None)
        if matched is None:
            out.append(suggestion)
            continue
        near = tuple(
            m
            for m in suggestion.near_matches
            if not (
                (matched.item_id is not None and m.item_id == matched.item_id)
                or (matched.reference_product_id is not None and m.reference_product_id == matched.reference_product_id)
            )
        )
        out.append(
            replace(
                suggestion,
                kind="merchandise_item" if suggestion.kind == "noise" else suggestion.kind,
                suggested_item_id=matched.item_id,
                suggested_item_name=matched.name,
                suggested_reference_product_id=matched.reference_product_id,
                match_confidence=max(suggestion.match_confidence, Decimal("0.9200")),
                pending_new_product=False,
                near_matches=near,
            )
        )
    return tuple(out)


def dedupe_assist_catalog_claims(
    suggestions: Sequence[ReceiptLineTriageSuggestion],
) -> tuple[ReceiptLineTriageSuggestion, ...]:
    """First line keeps a catalog claim; later echoes fall through to unmatched / no Similar.

    Prevents the same supplier product from repeating as Link/Similar across AI lines when
    weak OCR neighbors stamp the same top-N onto every unmatched row.
    """
    claimed: set[str] = set()
    out: list[ReceiptLineTriageSuggestion] = []
    for suggestion in suggestions:
        suggested_id = suggestion.suggested_item_id
        suggested_name = suggestion.suggested_item_name
        suggested_ref = suggestion.suggested_reference_product_id
        match_conf = suggestion.match_confidence
        pending = suggestion.pending_new_product

        if suggested_id is not None or suggested_ref is not None or (suggested_name or "").strip():
            key = _catalog_identity_key(
                item_id=suggested_id,
                reference_product_id=suggested_ref,
                name=suggested_name,
            )
            if key in claimed:
                suggested_id = None
                suggested_name = None
                suggested_ref = None
                match_conf = Decimal("0.0000")
                pending = suggestion.kind == "merchandise_item"
            else:
                claimed.add(key)

        near: list[CatalogNearMatch] = []
        for match in suggestion.near_matches:
            key = _catalog_identity_key(
                item_id=match.item_id,
                reference_product_id=match.reference_product_id,
                name=match.name,
            )
            if key in claimed:
                continue
            claimed.add(key)
            near.append(match)

        out.append(
            replace(
                suggestion,
                suggested_item_id=suggested_id,
                suggested_item_name=suggested_name,
                suggested_reference_product_id=suggested_ref,
                match_confidence=match_conf,
                pending_new_product=pending,
                near_matches=tuple(near),
            )
        )
    return tuple(out)


def _is_structural_noise(text: str) -> bool:
    """True for invoice boilerplate and weak address hits without product shape.

    Strong merchandise shape (SKU / unit+qty) wins over weak street-abbrev hits such as
    ``cr 50 tabletas…``, which would otherwise look like Carrera 50.
    """
    stripped = text.strip()
    if not stripped:
        return True
    if is_receipt_boilerplate_line(stripped):
        return True
    if _ADDRESS_NOISE_RE.search(stripped):
        return not _has_strong_product_shape(stripped)
    return False


def _normalize_feedback_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _hint_for_line(
    line: ReceiptLineInput,
    hints_by_index: Mapping[int, PriorFeedbackHint],
    hints_by_text: Mapping[str, PriorFeedbackHint],
) -> PriorFeedbackHint | None:
    return hints_by_index.get(line.line_index) or hints_by_text.get(_normalize_feedback_text(line.raw_text))


def _feedback_instruction(hint: PriorFeedbackHint | None) -> str:
    if hint is None:
        return ""
    if hint.chosen_catalog_name:
        return (
            f" Prior human catalog choice: link line to '{hint.chosen_catalog_name}' "
            "(prefer that supplier catalog match; treat as strong corroboration)."
        )
    if hint.vote == "up":
        return (
            f" Prior reviewer feedback: thumbs-up on kind={hint.kind_shown} (treat as corroboration, not a hard rule)."
        )
    reason = hint.reason or "unspecified"
    return (
        f" Prior reviewer feedback: thumbs-down on kind={hint.kind_shown}"
        f" reason={reason}. Prefer correcting toward that reason when the OCR text agrees."
    )


def _apply_feedback_to_kind(
    kind: LineKind,
    hint: PriorFeedbackHint | None,
) -> tuple[LineKind, Decimal | None]:
    """Soft-correct deterministic kind from a prior down-vote reason (never invents stock)."""
    if hint is None or hint.vote != "down" or not hint.reason:
        return kind, None
    if hint.reason == "should_be_noise":
        return "noise", Decimal("0.8200")
    if hint.reason == "should_be_merchandise":
        return "merchandise_item", Decimal("0.8200")
    return kind, None


def build_receipt_line_triage_questions(  # pylint: disable=too-many-locals
    *,
    lines: Sequence[ReceiptLineInput],
    candidates: Sequence[ReceiptCandidateInput],
    feedback_hints: Sequence[PriorFeedbackHint] = (),
    intake_context: str = "general",
) -> tuple[str, dict[str, dict[str, Any]], dict[int, dict[str, ReceiptCandidateInput]]]:
    """Build bounded <=6k-token state and per-line Kev questions (capped at 25 lines).

    Optional ``feedback_hints`` from store-and-review votes are injected into ``state``
    and kind instructions. They do not change Kev model weights and do not finalize.
    """
    capped_lines = tuple(lines[:_MAX_LINES])
    hints_by_index = {h.line_index: h for h in feedback_hints}
    hints_by_text = {_normalize_feedback_text(h.raw_text): h for h in feedback_hints if h.raw_text.strip()}
    state_parts: list[str] = [
        f"Extracted invoice lines for classification (DEC-RI-4/5; intake_context={intake_context}):",
        "Reviewer feedback below is advisory context for this run only; do not invent stock.",
    ]
    if feedback_hints:
        state_parts.append("Prior reviewer feedback (store-and-review):")
        for prior in feedback_hints[:40]:
            catalog_tag = f" catalog_choice={prior.chosen_catalog_name}" if prior.chosen_catalog_name else ""
            state_parts.append(
                f"  feedback L{prior.line_index} vote={prior.vote} reason={prior.reason or '-'} "
                f"kind_shown={prior.kind_shown}{catalog_tag} text={prior.raw_text[:120]}"
            )
    questions: dict[str, dict[str, Any]] = {}
    candidate_ordinals_by_line: dict[int, dict[str, ReceiptCandidateInput]] = {}
    # Strong exclusive tops claimed earlier → later lines omit them so Kev can choose unmatched.
    reserved_keys: set[str] = set()

    for line in capped_lines:
        available = tuple(
            c
            for c in candidates
            if _catalog_identity_key(
                item_id=c.item_id,
                reference_product_id=c.reference_product_id,
                name=c.name,
            )
            not in reserved_keys
        )
        top = rank_top_candidates(line.raw_text, available, top_k=5, intake_context=intake_context)
        ordinal_map = {f"C{idx + 1}": cand for idx, (cand, _score) in enumerate(top)}
        candidate_ordinals_by_line[line.line_index] = ordinal_map
        if top and top[0][1] >= _NEAR_MATCH_PROMOTE_MIN:
            top_cand = top[0][0]
            reserved_keys.add(
                _catalog_identity_key(
                    item_id=top_cand.item_id,
                    reference_product_id=top_cand.reference_product_id,
                    name=top_cand.name,
                )
            )
        line_hint = _hint_for_line(line, hints_by_index, hints_by_text)

        cand_summary = (
            ", ".join(f"{ord_key}={cand.name} ({cand.base_uom})" for ord_key, cand in ordinal_map.items()) or "none"
        )
        miss_tag = " parser_miss=true" if line.parser_miss else ""
        feedback_tag = ""
        if line_hint is not None:
            feedback_tag = f" | prior_feedback={line_hint.vote}:{line_hint.reason or line_hint.kind_shown}"
        state_parts.append(
            f"[L{line.line_index} p{line.page_number}{miss_tag}] {line.raw_text[:180]} | "
            f"candidates: {cand_summary}{feedback_tag}"
        )

        kind_instructions = (
            (
                f"Classify invoice line L{line.line_index}. This OCR row was missed by the merchandise "
                "parser — decide if it is a real product the invoice includes (SKU/qty/price/unit rows "
                "count as merchandise; PBX/phone, factura number, and buyer/seller legal-name+NIT "
                "headers are noise)."
                if line.parser_miss
                else f"Classify invoice line L{line.line_index}."
            )
            + _feedback_instruction(line_hint)
            + tax_column_instruction(line.raw_text)
        )
        questions[f"line_{line.line_index}_kind"] = {
            "type": "choice",
            "instructions": kind_instructions,
            "criteria": {
                "merchandise_item": (
                    "Physical inventory or feed ration/ingredient product purchased for stock (often has "
                    "supplier code, qty, unit price, and pack unit such as BTO/BULTO/SACO/TON/M3/UNIDAD/LT/ML/KG)"
                ),
                "non_inventory_charge": "Freight, shipping, handling, or delivery fee (DEC-RI-4)",
                "tax_or_retention": "VAT, sales tax, or withholding summary (not a product row with an IVA % column)",
                "discount": "Line or invoice discount",
                "noise": (
                    "Header/footer boilerplate: page numbers, street addresses, bank/payment "
                    "terms, PBX/phone/city, factura/DIAN ranges, buyer/seller legal name+NIT, "
                    "VENC/LOTE-only rows, amount-in-words (SON:), SAP/software footers, legal "
                    "disclaimers, signature blocks, or other non-billable text"
                ),
            },
        }
        match_criteria = {
            ord_key: (
                f"Matches {'supplier item' if cand.item_id is not None else 'org product'} "
                f"{cand.name} ({cand.base_uom})"
            )
            for ord_key, cand in ordinal_map.items()
        }
        match_criteria["unmatched"] = "No listed catalog candidate matches this line"
        catalog_hint = ""
        if line_hint is not None and line_hint.chosen_catalog_name:
            catalog_hint = (
                f" A human already linked this OCR line to '{line_hint.chosen_catalog_name}' — "
                "prefer that candidate when listed; otherwise unmatched."
            )
        questions[f"line_{line.line_index}_catalog_match"] = {
            "type": "choice",
            "instructions": (
                f"Pick best catalog candidate for line L{line.line_index}. "
                "Choose unmatched when no remaining candidate is a real product match "
                "(candidates already claimed by an earlier line are omitted)."
                f"{catalog_hint}"
            ),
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


def _coerce_kev_kind(line: ReceiptLineInput, kind: LineKind, kind_conf: Decimal) -> LineKind:
    """Override low-confidence Kev ``noise`` when the OCR row still looks like merchandise."""
    if kind != "noise":
        return kind
    if kind_conf >= Decimal("0.8500"):
        return kind
    if _is_structural_noise(line.raw_text) or _is_charge_or_tax_line(line.raw_text):
        return kind
    if _has_strong_product_shape(line.raw_text) or _looks_like_name_only_product(line.raw_text):
        return "merchandise_item"
    return kind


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
    kind = _coerce_kev_kind(line, kind, kind_conf)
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
        suggested_reference_product_id=(matched_cand.reference_product_id if matched_cand is not None else None),
        match_confidence=match_conf.quantize(Decimal("0.0001")),
        requires_medical_compliance_review=med_score >= Decimal("0.50"),
        medical_compliance_score=med_score,
    )


def synthesize_receipt_kev_triage(
    *,
    receipt_import_id: UUID,
    lines: Sequence[ReceiptLineInput],
    candidates: Sequence[ReceiptCandidateInput],
    candidate_ordinals_by_line: Mapping[int, Mapping[str, ReceiptCandidateInput]],
    choice_answers: Mapping[str, tuple[str, Decimal]],
    noul_answers: Mapping[str, Decimal],
    intake_context: str = "general",
    feedback_hints: Sequence[PriorFeedbackHint] = (),
) -> ReceiptAiAssistResult:
    """Translate Kev System One answers into advisory ``ReceiptAiAssistResult``."""
    enriched = tuple(
        enrich_line_suggestion(
            _suggestion_from_kev_line(
                line,
                ordinal_map=candidate_ordinals_by_line.get(line.line_index, {}),
                choice_answers=choice_answers,
                noul_answers=noul_answers,
            ),
            candidates=candidates,
            parser_miss=line.parser_miss,
            intake_context=intake_context,
        )
        for line in lines[:_MAX_LINES]
    )
    suggestions = dedupe_assist_catalog_claims(
        apply_catalog_choice_hints(
            enriched,
            feedback_hints=feedback_hints,
            candidates=candidates,
        )
    )

    return ReceiptAiAssistResult(
        receipt_import_id=receipt_import_id,
        source="kev-0.8b",
        degraded=False,
        degraded_reason=None,
        lines_evaluated=len(suggestions),
        lines=suggestions,
    )


def deterministic_receipt_line_fallback(  # pylint: disable=too-many-locals
    *,
    receipt_import_id: UUID,
    lines: Sequence[ReceiptLineInput],
    candidates: Sequence[ReceiptCandidateInput],
    degraded_reason: str = "kev_unavailable",
    feedback_hints: Sequence[PriorFeedbackHint] = (),
    intake_context: str = "general",
) -> ReceiptAiAssistResult:
    """Rule-based fallback when Kev-0.8B is unconfigured or unreachable."""
    hints_by_index = {h.line_index: h for h in feedback_hints}
    hints_by_text = {_normalize_feedback_text(h.raw_text): h for h in feedback_hints if h.raw_text.strip()}
    suggestions: list[ReceiptLineTriageSuggestion] = []

    for line in lines:
        text = line.raw_text.strip()
        productish = _looks_like_product_line(text)
        # Freight / tax / discount labels win only when the row is not a product
        # (names may embed "(IVA 19%)" without being tax lines). Leading ``FLETE …``
        # stays a charge even when granel/tolva unit tokens make the row productish.
        if _NON_INVENTORY_RE.search(text) and (_LEADING_NON_INVENTORY_RE.match(text) or not productish):
            kind: LineKind = "non_inventory_charge"
            kind_conf = Decimal("0.8500")
        elif _TAX_RE.search(text) and not productish:
            kind = "tax_or_retention"
            kind_conf = Decimal("0.8500")
        elif _DISCOUNT_RE.search(text) and not productish:
            kind = "discount"
            kind_conf = Decimal("0.8000")
        elif _is_structural_noise(text):
            kind = "noise"
            kind_conf = Decimal("0.8000")
        else:
            kind = "merchandise_item"
            kind_conf = Decimal("0.9200") if not line.parser_miss else Decimal("0.7000")
        line_hint = _hint_for_line(line, hints_by_index, hints_by_text)
        kind, override_conf = _apply_feedback_to_kind(kind, line_hint)
        if override_conf is not None:
            kind_conf = override_conf

        suggested_id: UUID | None = None
        suggested_name: str | None = None
        suggested_ref: UUID | None = None
        match_conf = Decimal("0.0000")
        if kind == "merchandise_item":
            top = rank_top_candidates(text, candidates, top_k=1, intake_context=intake_context)
            if top and top[0][1] >= Decimal("0.7200"):
                suggested_id = top[0][0].item_id
                suggested_name = top[0][0].name
                suggested_ref = top[0][0].reference_product_id
                match_conf = top[0][1]

        med_match = bool(_MEDICAL_COMPLIANCE_RE.search(text))
        med_score = Decimal("0.8500") if med_match else Decimal("0.0500")

        suggestions.append(
            enrich_line_suggestion(
                ReceiptLineTriageSuggestion(
                    line_index=line.line_index,
                    page_number=line.page_number,
                    raw_text=line.raw_text,
                    kind=kind,
                    kind_confidence=kind_conf,
                    suggested_item_id=suggested_id,
                    suggested_item_name=suggested_name,
                    suggested_reference_product_id=suggested_ref,
                    match_confidence=match_conf,
                    requires_medical_compliance_review=med_match,
                    medical_compliance_score=med_score,
                ),
                candidates=candidates,
                parser_miss=line.parser_miss,
                intake_context=intake_context,
            )
        )

    hinted = apply_catalog_choice_hints(
        suggestions,
        feedback_hints=feedback_hints,
        candidates=candidates,
    )
    deduped = dedupe_assist_catalog_claims(hinted)
    return ReceiptAiAssistResult(
        receipt_import_id=receipt_import_id,
        source="deterministic_fallback",
        degraded=True,
        degraded_reason=degraded_reason,
        lines_evaluated=len(deduped),
        lines=deduped,
    )
