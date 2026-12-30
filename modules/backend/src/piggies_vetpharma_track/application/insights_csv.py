"""Turn an Insights JSON body into CSV rows. Omitted money fields stay omitted.

Lives in the application layer so workers and HTTP handlers share it without
infrastructure importing presentation.
"""

from __future__ import annotations

import csv
import dataclasses
import re
from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from typing import Any
from uuid import UUID

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")
_CSV_CONTROL_PREFIXES = ("\t", "\r")
_SIGNED_NUMBER_RE = re.compile(r"^[+-]\d+(?:\.\d+)?$")


def neutralize_csv_cell(value: str) -> str:
    """Prefix spreadsheet formula triggers so Excel/Calc treat cells as literal text."""
    if not value:
        return value
    if value[0] in _CSV_CONTROL_PREFIXES:
        return f"'{value}"
    stripped = value.lstrip(" ")
    if stripped and stripped[0] in _CSV_FORMULA_PREFIXES and not _SIGNED_NUMBER_RE.fullmatch(stripped):
        return f"'{value}"
    return value


def _json_value(value: Any) -> Any:
    """Convert application dataclasses and scalars to JSON-like primitives for CSV export."""
    if value is None:
        return None
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: converted
            for field in dataclasses.fields(value)
            if (converted := _json_value(getattr(value, field.name))) is not None
        }
    if isinstance(value, dict):
        return {str(k): converted for k, v in value.items() if (converted := _json_value(v)) is not None}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value) if isinstance(value, (Decimal, UUID)) else value


def serialize_insights_payload(payload: Any) -> dict[str, Any]:
    """Serialize an Insights handler result (dataclass or mapping) for ``to_csv``."""
    result = _json_value(payload)
    if not isinstance(result, dict):
        raise TypeError(f"expected dataclass or mapping, got {type(payload).__name__}")
    return result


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
        writer.writerow([neutralize_csv_cell(path), neutralize_csv_cell(value)])
    return buffer.getvalue()


def row_count(csv_text: str) -> int:
    """Data rows, excluding the header."""
    return max(csv_text.count("\n") - 1, 0)
