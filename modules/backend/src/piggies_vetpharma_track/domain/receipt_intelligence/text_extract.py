"""Page text layout for receipt assembly. No PDF library and no network call.

A caller supplies positioned tokens (from an embedded-text reader or OCR). Thin
pages are marked ``ocr_required``. This module never invents text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MIN_EMBEDDED_ALNUM = 12
METHOD_EMBEDDED_TEXT = "embedded_text"
METHOD_OCR_REQUIRED = "ocr_required"
_Y_TOLERANCE = 2.5
_WS_RE = re.compile(r"[ \t\u00a0\u2009]+")


def normalize_extracted_line(text: str) -> str:
    """Normalize PDF/OCR line noise without inventing tokens."""
    cleaned = text.replace("\u00ad", "").replace("\ufeff", "")
    cleaned = cleaned.replace("–", "-").replace("—", "-")
    return _WS_RE.sub(" ", cleaned).strip()


@dataclass(frozen=True, slots=True)
class TextToken:
    """One text run with its page position. ``y`` grows upward, as in PDF space."""

    text: str
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    """Text found on one PDF page, plus how it was obtained."""

    page_number: int
    text: str
    input_method: str
    tokens: tuple[TextToken, ...] = ()


@dataclass(frozen=True, slots=True)
class TextExtraction:
    """Per-page text. ``page_ownership_unresolved`` blocks assembly."""

    pages: tuple[ExtractedPage, ...]
    page_ownership_unresolved: bool


def alphanumeric_count(text: str) -> int:
    """Count letters and digits. Whitespace and punctuation do not qualify as text."""
    return sum(character.isalnum() for character in text)


def method_for(text: str) -> str:
    """Mark a page ``ocr_required`` when embedded text is too thin to assemble."""
    if alphanumeric_count(text) < MIN_EMBEDDED_ALNUM:
        return METHOD_OCR_REQUIRED
    return METHOD_EMBEDDED_TEXT


def visual_lines(tokens: tuple[TextToken, ...] | list[TextToken]) -> tuple[str, ...]:
    """Group tokens that share a baseline into reading-order lines.

    Repeated draws of the same run (common in invoice PDFs) are dropped.
    A page break is not implied here; the caller keeps one page at a time.
    """
    unique: list[TextToken] = []
    seen: set[tuple[float, float, str]] = set()
    for token in tokens:
        text = normalize_extracted_line(token.text)
        if not text:
            continue
        key = (round(token.x, 1), round(token.y, 1), text)
        if key in seen:
            continue
        seen.add(key)
        unique.append(TextToken(text, token.x, token.y))
    unique.sort(key=lambda token: (-token.y, token.x))
    grouped: list[list[TextToken]] = []
    for token in unique:
        if not grouped or abs(token.y - grouped[-1][0].y) > _Y_TOLERANCE:
            grouped.append([token])
            continue
        grouped[-1].append(token)
    lines: list[str] = []
    for group in grouped:
        ordered = sorted(group, key=lambda token: token.x)
        kept: list[TextToken] = []
        for token in ordered:
            if any(token.text == prior.text and abs(token.x - prior.x) < 3 for prior in kept):
                continue
            kept.append(token)
        line = normalize_extracted_line(" ".join(token.text for token in kept))
        if line:
            lines.append(line)
    return merge_wrapped_receipt_lines(tuple(lines))


# Do not absorb footer total labels into the prior merchandise/amount line.
_TOTAL_LABEL_ONLY = re.compile(
    r"^(?:valor\s+total|total\s+a\s+pagar|subtotal(?:\s+p[aá]gina)?|total|"
    r"(?:(?:valor|total|suma)\s+)?(?:iva|retenci[oó]n|descuento|flete|cargo)(?:es|s)?)\s*$",
    re.IGNORECASE,
)


def merge_wrapped_receipt_lines(lines: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Join hyphenated or unit-only PDF wraps into one merchandise row."""
    normalized = tuple(normalize_extracted_line(line) for line in lines if normalize_extracted_line(line))
    if not normalized:
        return ()
    merged: list[str] = [normalized[0]]
    for line in normalized[1:]:
        prev = merged[-1]
        if prev.endswith("-") and line[:1].isalpha():
            stem = prev[:-1]
            # Pack-size hyphen (``3.6 LT-`` / ``UNIDAD``) keeps a space; mid-word wraps concatenate.
            if stem[-1:].isdigit() or stem.upper().endswith(("LT", "ML", "KG", "MG", "UN", "UND")):
                merged[-1] = f"{stem} {line}"
            else:
                merged[-1] = stem + line
            continue
        # Trailing unit-only wrap: ``… 37.500 ALCOHOL BLLA`` / ``UNIDAD``
        # Keep SUBTOTAL / IVA / TOTAL as their own lines so totals assembly can see them.
        looks_like_unit = line.isupper() and len(line.split()) <= 3
        has_alpha_only = any(ch.isalpha() for ch in line) and not any(ch.isdigit() for ch in line)
        unit_continuation = looks_like_unit and has_alpha_only and _TOTAL_LABEL_ONLY.match(line) is None
        if (
            len(prev) >= 8
            and not prev.endswith((".", ":", ";"))
            and unit_continuation
            and any(ch.isdigit() for ch in prev)
        ):
            merged[-1] = f"{prev} {line}"
            continue
        merged.append(line)
    return tuple(merged)
