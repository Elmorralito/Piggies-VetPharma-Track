"""Create a stockable inventory item from a reference product (supplier offer)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import (
    CatalogWriter,
    CreateInventoryItemRequest,
    InventoryItemDetail,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import CATALOG_MANAGE
from piggies_vetpharma_track.reference import require_currency


@dataclass(frozen=True, slots=True)
class CreateInventoryItemCommand:  # pylint: disable=too-many-instance-attributes
    """Create item linked to an existing reference product."""

    reference_product_id: UUID
    code: str | None = None
    name: str | None = None
    presentation: str | None = None
    supplier_sku: str | None = None
    supplier_id: UUID | None = None
    unit_price: Decimal | None = None
    currency: str | None = None
    sack_weight: Decimal | None = None
    iva_percent: Decimal | None = None


class CreateInventoryItemHandler:
    """class CreateInventoryItemHandler."""

    def __init__(
        self,
        *,
        writer: CatalogWriter,
        authorizer: AuthorizeSiteScopedActionHandler,
        uow: UnitOfWork,
    ) -> None:
        self._writer = writer
        self._authorizer = authorizer
        self._uow = uow

    def handle(
        self,
        *,
        context: AuthContext,
        command: CreateInventoryItemCommand,
    ) -> InventoryItemDetail:
        """function handle."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            CATALOG_MANAGE,
        )
        currency = require_currency(command.currency) if command.currency else None
        try:
            result = self._writer.create_item(
                tenant_id=context.tenant_id,
                request=CreateInventoryItemRequest(
                    reference_product_id=command.reference_product_id,
                    code=command.code,
                    name=command.name,
                    presentation=command.presentation,
                    supplier_sku=command.supplier_sku,
                    supplier_id=command.supplier_id,
                    unit_price=command.unit_price,
                    currency=currency,
                    sack_weight=command.sack_weight,
                    iva_percent=command.iva_percent,
                    created_by_user_id=context.user_id,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
