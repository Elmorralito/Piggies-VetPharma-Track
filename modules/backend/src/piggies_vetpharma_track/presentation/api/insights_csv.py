"""Turn an Insights JSON body into CSV rows. Omitted money fields stay omitted."""

from __future__ import annotations

import csv
from io import StringIO
from typing import Any


def _leaves(prefix: str, value: Any) -> list[tuple[str, str]]:
    if isinstance(value, dict):
        rows: list[tuple[str, str]] = []
        for key, entry in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(_leaves(path, entry))
        return rows
    if isinstance(value, list):
        rows = []
        for index, entry in enumerate(value):
            rows.extend(_leaves(f"{prefix}[{index}]", entry))
        return rows
    if value is None:
        return []
    return [(prefix, str(value))]


def to_csv(payload: dict[str, Any]) -> str:
    """One row per scalar. List indexes keep tables aligned with the JSON the screen received."""
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["path", "value"])
    for path, value in _leaves("", payload):
        writer.writerow([path, value])
    return buffer.getvalue()


def row_count(csv_text: str) -> int:
    """Data rows, excluding the header."""
    return max(csv_text.count("\n") - 1, 0)
