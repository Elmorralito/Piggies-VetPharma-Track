"""Update mutable attributes on an existing inventory item (including feed sack_weight)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.catalog_query import (
    CatalogWriter,
    InventoryItemDetail,
    UpdateInventoryItemRequest,
)
from piggies_vetpharma_track.application.ports.unit_of_work import UnitOfWork
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.identity.permissions import CATALOG_MANAGE
from piggies_vetpharma_track.reference import require_currency


@dataclass(frozen=True, slots=True)
class UpdateInventoryItemCommand:  # pylint: disable=too-many-instance-attributes
    """Mutable fields on an existing stockable inventory item."""

    item_id: UUID
    name: str | None = None
    presentation: str | None = None
    clear_presentation: bool = False
    supplier_sku: str | None = None
    clear_supplier_sku: bool = False
    unit_price: Decimal | None = None
    currency: str | None = None
    clear_price: bool = False
    iva_percent: Decimal | None = None
    clear_iva_percent: bool = False
    sack_weight: Decimal | None = None
    clear_sack_weight: bool = False
    is_active: bool | None = None


class UpdateInventoryItemHandler:
    """Authorize CATALOG_MANAGE across the tenant, then update the item."""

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
        command: UpdateInventoryItemCommand,
    ) -> InventoryItemDetail:
        """Validate optional currency and persist item attribute changes."""
        self._authorizer.assert_any_site_ledger_write(
            context,
            CATALOG_MANAGE,
        )
        currency = require_currency(command.currency) if command.currency else None
        try:
            result = self._writer.update_item(
                tenant_id=context.tenant_id,
                item_id=command.item_id,
                request=UpdateInventoryItemRequest(
                    name=command.name,
                    presentation=command.presentation,
                    clear_presentation=command.clear_presentation,
                    supplier_sku=command.supplier_sku,
                    clear_supplier_sku=command.clear_supplier_sku,
                    unit_price=command.unit_price,
                    currency=currency,
                    clear_price=command.clear_price,
                    iva_percent=command.iva_percent,
                    clear_iva_percent=command.clear_iva_percent,
                    sack_weight=command.sack_weight,
                    clear_sack_weight=command.clear_sack_weight,
                    is_active=command.is_active,
                ),
            )
            self._uow.commit()
        except Exception:
            self._uow.rollback()
            raise
        return result
