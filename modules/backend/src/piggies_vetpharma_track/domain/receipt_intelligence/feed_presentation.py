"""Pure domain extraction for animal feed packaging, sack weights, bulk units, and stage hints."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

_SACK_SPEC_RE = re.compile(
    r"\b(?:BTO|BTOS|BULTO|BULTOS|SACO|SACOS|SACK|SACKS|BAG|BAGS|BOLSA|BOLSAS|PACK)\b"
    r"(?:\s+(?:DE|X|POR))?\s*(?P<wt>\d+(?:[.,]\d+)?)\s*"
    r"(?P<uom>KG|KGS|KILO|KILOS|LB|LBS|G|GR|TON|TONS|TONELADA|TONELADAS|TM|MT)\b",
    re.IGNORECASE,
)
_PACK_WEIGHT_RE = re.compile(
    r"\b(?:X|POR)\s*(?P<wt>\d+(?:[.,]\d+)?)\s*(?P<uom>KG|KGS|KILO|KILOS|LB|LBS|TON|TONS|TONELADA|TONELADAS|TM|MT)\b",
    re.IGNORECASE,
)
# ``PDO 40K``: a bare ``K`` after a number is kilograms. Read only on rows that already read as feed.
_BARE_K_WEIGHT_RE = re.compile(r"(?<![\w.,])(?P<wt>\d{1,3}(?:[.,]\d+)?)\s*K(?:GS?)?\b", re.IGNORECASE)
_SACK_WORD_RE = re.compile(r"\b(?:BTO|BTOS|BULTO|BULTOS|SACO|SACOS|SACK|SACKS|BAG|BAGS)\b", re.IGNORECASE)
_BULK_VOL_RE = re.compile(
    r"\b(?:GRANEL|TOLVA|BULK)\b.*\b(?P<uom>M3|LT|LTS|L)\b|\b(?P<m3>M3)\b",
    re.IGNORECASE,
)
_TON_WORD_RE = re.compile(r"\b(?:TONELADA(?:S)?|TONS?|TM|MT)\b", re.IGNORECASE)
_BULK_WEIGHT_RE = re.compile(
    r"\b(?:TONELADA(?:S)?|TONS?|TM|MT|GRANEL|TOLVA|BULK)\b",
    re.IGNORECASE,
)
_FEED_PRODUCT_RE = re.compile(
    r"\b(bto|btos|bulto|bultos|saco|sacos|concentrado|balanceado|premezcla|premix|"
    r"preiniciador|iniciador|precebo|lech[oó]n|levante|crecimiento|engorde|ceba|"
    r"finalizador|gestaci[oó]n|lactancia|maternidad|reemplazo|verraco|cerda|madres|"
    r"ma[ií]z|sorgo|soya|torta\s+de\s+soya|harina|salvado|afrecho|mogolla|"
    r"melaza|n[uú]cleo|sal\s+mineral|pienso|granel|tolva)\b",
    re.IGNORECASE,
)
# Medicine and supplies. A stage word in these rows is the animal they treat, not the ration.
_NON_RATION_RE = re.compile(
    r"\b(vacunas?|antibi[oó]ticos?|jeringas?|agujas?|medicamentos?|desparasitantes?|ivermectina)\b",
    re.IGNORECASE,
)
# Stage codes are the feed vocabulary, not tenant catalog codes. The tenant's production stages are
# admin-defined, so routing matches these codes against the stage codes the tenant actually uses.
# Lechón and precebo are the pre-baiting feed. Preiniciador, iniciador, and starter are destete (nursery).
_STAGE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(lech[oó]n(?:es)?|precebo)\b", re.IGNORECASE), "prebaiting"),
    (re.compile(r"\b(preiniciador|iniciador|destete|nursery|starter)\b", re.IGNORECASE), "nursery"),
    (re.compile(r"\b(levante|crecimiento|grower)\b", re.IGNORECASE), "grower"),
    (re.compile(r"\b(engorde|ceba|finalizador|finisher)\b", re.IGNORECASE), "finisher"),
    (re.compile(r"\b(gestaci[oó]n|lactancia|maternidad|cerdas?|madres?|sow)\b", re.IGNORECASE), "sow"),
    (re.compile(r"\b(verraco|boar)\b", re.IGNORECASE), "boar"),
)
_UNIT_TOKEN_NORMALIZATION: dict[str, str] = {
    "KG": "kg",
    "KGS": "kg",
    "KILO": "kg",
    "KILOS": "kg",
    "LB": "lb",
    "LBS": "lb",
    "G": "g",
    "GR": "g",
    "TON": "ton",
    "TONS": "ton",
    "TONELADA": "ton",
    "TONELADAS": "ton",
    "TM": "ton",
    "MT": "ton",
    "L": "L",
    "LT": "L",
    "LTS": "L",
    "M3": "m3",
}


@dataclass(frozen=True, slots=True)
class FeedPresentationParse:
    """Extracted feed package kind, entry unit, sack net weight, and swine stage."""

    package_kind: str = "unknown"
    uom_code: str | None = None
    unit_weight: Decimal | None = None
    unit_weight_uom: str | None = None
    inferred_stage: str | None = None
    feed_signal: bool = False


def has_feed_product_signal(text: str) -> bool:
    """True when line text contains animal feed, ration, sack, or bulk grain vocabulary."""
    return bool(_FEED_PRODUCT_RE.search(text))


def _normalize_weight_uom_token(token: str) -> str:
    folded = token.strip().upper()
    return _UNIT_TOKEN_NORMALIZATION.get(folded, token.lower())


def _parse_sack_weight(token: str) -> Decimal | None:
    try:
        return Decimal(token.strip().replace(",", "."))
    except InvalidOperation:
        return None


def _infer_feed_stage(text: str) -> str | None:
    for pattern, stage in _STAGE_PATTERNS:
        if pattern.search(text):
            return stage
    return None


def parse_feed_presentation(
    description: str,
    *,
    raw_text: str = "",
    inline_uom: str | None = None,
) -> FeedPresentationParse:
    """Extract sack count/weight (`BTO X 40 KG`), bulk units (`TON`/`M3`), and feed stage."""
    combined = f"{description} {raw_text}".strip()
    feed_signal = has_feed_product_signal(combined)
    # Medicine and equipment that name a stage animal ("VACUNA PARA CERDAS") are not rations, so no stage.
    stage = None if _NON_RATION_RE.search(combined) else _infer_feed_stage(combined)

    sack_match = _SACK_SPEC_RE.search(combined)
    if sack_match is None and feed_signal:
        sack_match = _PACK_WEIGHT_RE.search(combined)
    if sack_match is None and (feed_signal or stage is not None):
        # A stage word on a row that is not medicine (``CERDAS … PDO 40K``) is a ration too.
        sack_match = _BARE_K_WEIGHT_RE.search(combined)
    if sack_match is not None:
        weight = _parse_sack_weight(sack_match.group("wt"))
        weight_uom = _normalize_weight_uom_token(sack_match.groupdict().get("uom") or "KG")
        if weight is not None and weight > 0:
            return FeedPresentationParse(
                package_kind="sack",
                uom_code=inline_uom or "sack",
                unit_weight=weight,
                unit_weight_uom=weight_uom,
                inferred_stage=stage,
                feed_signal=True,
            )

    if _SACK_WORD_RE.search(combined) or inline_uom == "sack":
        return FeedPresentationParse(
            package_kind="sack",
            uom_code="sack",
            inferred_stage=stage,
            feed_signal=True,
        )

    vol_match = _BULK_VOL_RE.search(combined)
    if vol_match is not None or inline_uom in {"L", "m3"}:
        vol_token = inline_uom or (vol_match.group("uom") or vol_match.group("m3") if vol_match else "L")
        if vol_match is not None or feed_signal:
            return FeedPresentationParse(
                package_kind="bulk_volume",
                uom_code=_normalize_weight_uom_token(vol_token),
                inferred_stage=stage,
                feed_signal=feed_signal,
            )

    bulk_wt = _BULK_WEIGHT_RE.search(combined)
    if bulk_wt is not None or inline_uom in {"kg", "ton", "lb"}:
        if inline_uom in {"kg", "ton", "lb"}:
            uom_code = inline_uom
        elif _TON_WORD_RE.search(combined) is not None:
            uom_code = "ton"
        else:
            uom_code = "kg"
        if bulk_wt is not None or feed_signal:
            return FeedPresentationParse(
                package_kind="bulk_weight",
                uom_code=uom_code,
                inferred_stage=stage,
                feed_signal=True,
            )

    return FeedPresentationParse(
        package_kind="unknown",
        uom_code=inline_uom,
        inferred_stage=stage,
        feed_signal=feed_signal,
    )
