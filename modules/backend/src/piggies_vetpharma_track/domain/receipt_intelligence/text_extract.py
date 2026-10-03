"""Page text layout for receipt assembly. No PDF library and no network call.

A caller supplies positioned tokens (from an embedded-text reader or OCR). Thin
pages are marked ``ocr_required``. This module never invents text.
"""

from __future__ import annotations

from dataclasses import dataclass

MIN_EMBEDDED_ALNUM = 12
METHOD_EMBEDDED_TEXT = "embedded_text"
METHOD_OCR_REQUIRED = "ocr_required"
_Y_TOLERANCE = 2.0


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
        text = token.text.strip()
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
        line = " ".join(token.text for token in kept).strip()
        if line:
            lines.append(line)
    return tuple(lines)
