"""Purchase-order header status vocabulary (derived, not stored).

Header status is computed from lifecycle facts and line receipt quantities
(FR-3.3). The physical model must not store a writable ``status`` column that
can drift from receipt facts (FR-3.1).
"""

from __future__ import annotations

PO_STATUS_DRAFT = "DRAFT"
PO_STATUS_CONFIRMED = "CONFIRMED"
PO_STATUS_PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
PO_STATUS_FULLY_RECEIVED = "FULLY_RECEIVED"

PO_HEADER_STATUSES: frozenset[str] = frozenset(
    {
        PO_STATUS_DRAFT,
        PO_STATUS_CONFIRMED,
        PO_STATUS_PARTIALLY_RECEIVED,
        PO_STATUS_FULLY_RECEIVED,
    }
)
