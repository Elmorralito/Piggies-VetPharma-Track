"""Port: list recent audited corrections for the ledger corrections module."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

KIND_LEDGER_MOVEMENT = "ledger_movement"
KIND_PURCHASE_ORDER = "purchase_order"
KIND_PURCHASE_ORDER_LINE = "purchase_order_line"
KIND_STOCK_TRANSFER = "stock_transfer"


@dataclass(frozen=True, slots=True)
class CorrectionAuditHit:  # pylint: disable=too-many-instance-attributes
    kind: str
    correction_id: UUID
    subject_id: UUID
    subject_label: str
    reason: str | None
    fields_changed: tuple[str, ...]
    created_at: datetime
    actor_user_id: UUID | None
    actor_email: str | None
    actor_display_name: str | None


@dataclass(frozen=True, slots=True)
class CorrectionAuditListQuery:
    site_ids: tuple[UUID, ...] | None
    limit: int = 50


class CorrectionAuditQuery(Protocol):
    def list_recent(
        self,
        *,
        tenant_id: UUID,
        query: CorrectionAuditListQuery,
    ) -> tuple[CorrectionAuditHit, ...]: ...
