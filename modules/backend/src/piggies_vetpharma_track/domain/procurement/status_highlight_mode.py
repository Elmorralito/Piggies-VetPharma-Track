"""Where procurement tables apply Calm Workshop status color."""

from __future__ import annotations

PROCUREMENT_STATUS_HIGHLIGHT_MODES: tuple[str, ...] = ("chip", "row", "none")
DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE = "chip"


def normalize_procurement_status_highlight_mode(value: object) -> str:
    if value is None:
        return DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE
    if not isinstance(value, str):
        raise ValueError("procurement_status_highlight_mode must be a string")
    mode = value.strip().lower()
    if mode not in PROCUREMENT_STATUS_HIGHLIGHT_MODES:
        raise ValueError(
            f"procurement_status_highlight_mode must be one of {', '.join(PROCUREMENT_STATUS_HIGHLIGHT_MODES)}"
        )
    return mode
