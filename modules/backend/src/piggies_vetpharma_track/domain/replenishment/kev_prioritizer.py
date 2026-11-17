"""Pure domain Kev-0.8B prioritizer & deterministic fallback for Replenishment drafts (FR-7.3)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

ReplenishmentDisposition = Literal[
    "approve_standard_po",
    "transfer_from_excess_site",
    "hold_verify_spike",
]

_MAX_DRAFTS = 20
_MAX_STATE_CHARS = 19000
_ZERO = Decimal("0")
_ONE = Decimal("1")


@dataclass(frozen=True, slots=True)
class DraftTriageContext:  # pylint: disable=too-many-instance-attributes
    """Scoped draft request features (never exposes unauthorized peer site IDs or balances)."""

    request_id: UUID
    item_id: UUID
    bin_id: UUID
    suggested_qty: Decimal
    quantity_uom: str
    on_hand: Decimal
    reorder_point: Decimal
    average_daily_demand: Decimal
    lead_time_days: Decimal
    safety_stock: Decimal
    peer_excess_available: bool


@dataclass(frozen=True, slots=True)
class PrioritizedDraftItem:
    """Advisory urgency & disposition for one draft replenishment request."""

    request_id: UUID
    item_id: UUID
    bin_id: UUID
    urgency_score: Decimal
    recommended_disposition: ReplenishmentDisposition
    disposition_confidence: Decimal
    peer_excess_available: bool


@dataclass(frozen=True, slots=True)
class ReplenishmentPrioritizationResult:
    """Advisory prioritization output (never auto-approves drafts; FR-7.3)."""

    source: str
    degraded: bool
    degraded_reason: str | None
    drafts_evaluated: int
    items: tuple[PrioritizedDraftItem, ...]
    latency_ms: int = 0


def build_replenishment_triage_questions(
    drafts: Sequence[DraftTriageContext],
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Build bounded <=6.5k-token state and per-draft urgency/disposition questions (<= 20 drafts)."""
    capped = tuple(drafts[:_MAX_DRAFTS])
    state_lines: list[str] = ["Pending draft replenishment requests (advisory triage only, FR-7.3):"]
    questions: dict[str, dict[str, Any]] = {}

    for idx, draft in enumerate(capped):
        days_left = (
            (draft.on_hand / draft.average_daily_demand).quantize(Decimal("0.1"))
            if draft.average_daily_demand > _ZERO
            else Decimal("999.0")
        )
        state_lines.append(
            f"[R{idx}] suggested={draft.suggested_qty} {draft.quantity_uom}, on_hand={draft.on_hand}, "
            f"rop={draft.reorder_point}, daily_demand={draft.average_daily_demand}, "
            f"lead_time={draft.lead_time_days}d, safety={draft.safety_stock}, "
            f"days_to_stockout={days_left}d, peer_excess_available={draft.peer_excess_available}"
        )
        questions[f"req_{idx}_urgency"] = {
            "type": "score",
            "instructions": f"Score 0 (low) to 1 (critical) urgency for replenishment draft R{idx}.",
            # Kev Score schema requires ordered scale anchors (unit interval).
            "criteria": ["0", "1"],
        }
        questions[f"req_{idx}_disposition"] = {
            "type": "choice",
            "instructions": f"Recommend human review disposition for replenishment draft R{idx}.",
            "criteria": {
                "approve_standard_po": "Approve standard supplier replenishment order",
                "transfer_from_excess_site": "Consider internal transfer when peer excess is available",
                "hold_verify_spike": "Hold briefly and verify whether demand spike or count drift occurred",
            },
        }

    return "\n".join(state_lines)[:_MAX_STATE_CHARS], questions


def synthesize_replenishment_kev_prioritization(
    drafts: Sequence[DraftTriageContext],
    *,
    score_answers: Mapping[str, Decimal],
    choice_answers: Mapping[str, tuple[str, Decimal]],
) -> ReplenishmentPrioritizationResult:
    """Map Kev answers onto sorted ``PrioritizedDraftItem`` tuples."""
    capped = tuple(drafts[:_MAX_DRAFTS])
    items: list[PrioritizedDraftItem] = []

    for idx, draft in enumerate(capped):
        urgency = score_answers.get(f"req_{idx}_urgency", Decimal("0.5000")).quantize(Decimal("0.0001"))
        disp_raw, disp_conf = choice_answers.get(
            f"req_{idx}_disposition",
            ("approve_standard_po", Decimal("0.5000")),
        )
        disposition: ReplenishmentDisposition = (
            disp_raw  # type: ignore[assignment]
            if disp_raw in {"approve_standard_po", "transfer_from_excess_site", "hold_verify_spike"}
            else "approve_standard_po"
        )
        if disposition == "transfer_from_excess_site" and not draft.peer_excess_available:
            disposition = "approve_standard_po"

        items.append(
            PrioritizedDraftItem(
                request_id=draft.request_id,
                item_id=draft.item_id,
                bin_id=draft.bin_id,
                urgency_score=urgency,
                recommended_disposition=disposition,
                disposition_confidence=disp_conf.quantize(Decimal("0.0001")),
                peer_excess_available=draft.peer_excess_available,
            )
        )

    items.sort(key=lambda row: (-row.urgency_score, str(row.request_id)))
    return ReplenishmentPrioritizationResult(
        source="kev-0.8b",
        degraded=False,
        degraded_reason=None,
        drafts_evaluated=len(items),
        items=tuple(items),
    )


def deterministic_replenishment_fallback(
    drafts: Sequence[DraftTriageContext],
    *,
    degraded_reason: str = "kev_unavailable",
) -> ReplenishmentPrioritizationResult:
    """Pure Piggies rule-based urgency & disposition fallback."""
    capped = tuple(drafts[:_MAX_DRAFTS])
    items: list[PrioritizedDraftItem] = []

    for draft in capped:
        if draft.on_hand <= _ZERO:
            urgency = Decimal("0.9800")
        elif draft.average_daily_demand > _ZERO:
            days_left = draft.on_hand / draft.average_daily_demand
            threshold = max(_ONE, draft.lead_time_days)
            if days_left <= threshold:
                ratio = min(_ONE, (_ONE - (days_left / threshold)))
                urgency = (Decimal("0.6500") + Decimal("0.3000") * ratio).quantize(Decimal("0.0001"))
            elif draft.on_hand <= draft.reorder_point:
                urgency = Decimal("0.5500")
            else:
                urgency = Decimal("0.2500")
        elif draft.on_hand <= draft.reorder_point:
            urgency = Decimal("0.6000")
        else:
            urgency = Decimal("0.2000")

        if draft.peer_excess_available:
            disposition: ReplenishmentDisposition = "transfer_from_excess_site"
            conf = Decimal("0.8000")
        elif _ZERO < draft.reorder_point < draft.on_hand:
            disposition = "hold_verify_spike"
            conf = Decimal("0.7000")
        else:
            disposition = "approve_standard_po"
            conf = Decimal("0.8000")

        items.append(
            PrioritizedDraftItem(
                request_id=draft.request_id,
                item_id=draft.item_id,
                bin_id=draft.bin_id,
                urgency_score=urgency,
                recommended_disposition=disposition,
                disposition_confidence=conf,
                peer_excess_available=draft.peer_excess_available,
            )
        )

    items.sort(key=lambda row: (-row.urgency_score, str(row.request_id)))
    return ReplenishmentPrioritizationResult(
        source="deterministic_fallback",
        degraded=True,
        degraded_reason=degraded_reason,
        drafts_evaluated=len(items),
        items=tuple(items),
    )
