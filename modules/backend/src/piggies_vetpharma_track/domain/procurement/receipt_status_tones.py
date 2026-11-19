"""Tenant-configurable row tones for receipt-import history (Operate scan cues).

Tones map to Calm Workshop soft fills (warn/ok/block/teal/info/neutral). Color
is never the only cue — the workbench always shows the state label too.
"""

from __future__ import annotations

from collections.abc import Mapping

RECEIPT_IMPORT_STATES: tuple[str, ...] = (
    "uploaded",
    "extracting",
    "needs_review",
    "pending_approval",
    "approved_for_apply",
    "finalized",
    "failed",
    "cancelled",
    "cancelled_by_approver",
)

RECEIPT_STATUS_TONES: tuple[str, ...] = (
    "neutral",
    "info",
    "warn",
    "ok",
    "danger",
    "teal",
)

# Defaults prioritise revision work: needs_review / pending_approval / failed stand out.
DEFAULT_RECEIPT_STATUS_ROW_TONES: dict[str, str] = {
    "uploaded": "neutral",
    "extracting": "info",
    "needs_review": "warn",
    "pending_approval": "teal",
    "approved_for_apply": "ok",
    "finalized": "ok",
    "failed": "danger",
    "cancelled": "neutral",
    "cancelled_by_approver": "neutral",
}


def normalize_receipt_status_row_tones(value: object) -> dict[str, str]:
    """Return a full state→tone map. Unknown keys/tones raise ``ValueError``."""
    if value is None:
        return dict(DEFAULT_RECEIPT_STATUS_ROW_TONES)
    if not isinstance(value, Mapping):
        raise ValueError("receipt_status_row_tones must be an object of state to tone")
    cleaned: dict[str, str] = dict(DEFAULT_RECEIPT_STATUS_ROW_TONES)
    for raw_state, raw_tone in value.items():
        if not isinstance(raw_state, str) or not isinstance(raw_tone, str):
            raise ValueError("receipt_status_row_tones keys and values must be strings")
        state = raw_state.strip()
        tone = raw_tone.strip()
        if state not in RECEIPT_IMPORT_STATES:
            raise ValueError(f"unknown receipt import state: {state or '(empty)'}")
        if tone not in RECEIPT_STATUS_TONES:
            raise ValueError(f"tone for {state} must be one of {', '.join(RECEIPT_STATUS_TONES)}")
        cleaned[state] = tone
    return cleaned
