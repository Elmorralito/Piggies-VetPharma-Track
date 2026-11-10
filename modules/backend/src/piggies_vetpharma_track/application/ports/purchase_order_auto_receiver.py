"""Port: receive every open line of a confirmed purchase order at its site in one step."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID


class PurchaseOrderAutoReceiver(Protocol):
    """Used when the tenant turned the separate site-receiving step off."""

    def receive_all(
        self,
        *,
        tenant_id: UUID,
        purchase_order_id: UUID,
        received_at: datetime,
        actor_user_id: UUID | None,
    ) -> int:
        """Receive the open quantity of each active line; return how many lines were received.

        The caller commits the surrounding Unit of Work.
        """
