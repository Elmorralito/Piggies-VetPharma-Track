"""Supplier-item IVA: learned from receipts, validated on the item API and in the repository."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pydantic
import pytest

from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    ExtractionSummary,
    LineFragmentWrite,
    ReceiptImportSnapshot,
    StoredDocument,
)
from piggies_vetpharma_track.application.use_cases.provision_receipt_catalog import (
    ProvisionReceiptCatalogHandler,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.catalog.errors import InvalidIvaPercentError
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import STATE_NEEDS_REVIEW
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import _parse_iva_percent
from piggies_vetpharma_track.presentation.api.schemas.catalog import (
    CreateInventoryItemRequestBody,
    UpdateInventoryItemRequestBody,
)

# Discount 10% and IVA 19% printed as columns: net unit 45.000, line total 107.100.
_IVA_LINE = "2 VAC002 VACUNA PORCILIS PRRS UND 2 50.000 10% 19% 107.100"
# No IVA column printed: the parser must not invent a rate.
_PLAIN_LINE = "1 IVERMECTINA 500 ML 2 45.000,00 90.000,00"


def _auth_context() -> AuthContext:
    return AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="ops@example.test",
        role_codes=("operator",),
    )


class _AllowAllAuthorizer:
    def assert_ledger_write(self, *_args, **_kwargs) -> None:
        return None

    def assert_any_site_ledger_write(self, *_args, **_kwargs) -> None:
        return None


def _snapshot(*, user_id, raw_text: str) -> ReceiptImportSnapshot:
    return ReceiptImportSnapshot(
        id=uuid4(),
        supplier_id=uuid4(),
        destination_site_id=uuid4(),
        destination_barn_id=uuid4(),
        destination_bin_id=None,
        intake_context="general",
        created_by_user_id=user_id,
        state=STATE_NEEDS_REVIEW,
        uploaded_at=datetime.now(UTC),
        document=StoredDocument(
            bundle_id=uuid4(),
            storage_key="ri/test/doc.pdf",
            sha256="a" * 64,
            mime_type="application/pdf",
            byte_size=1024,
            page_count=1,
            original_filename="invoice.pdf",
        ),
        extraction=ExtractionSummary(
            run_id=uuid4(),
            status="succeeded",
            input_method="text",
            blocking_codes=(),
            submission_blocked=False,
            invoice_numbers=("FAC-1",),
            page_artifact_count=1,
            lines=(LineFragmentWrite(page_number=1, line_index=0, raw_text=raw_text, continuation=False),),
        ),
    )


def _handler(*, catalog: MagicMock, imports: MagicMock) -> ProvisionReceiptCatalogHandler:
    orders = MagicMock()
    orders.find_purchase_order_by_number.return_value = None
    return ProvisionReceiptCatalogHandler(
        imports=imports,
        orders=orders,
        catalog=catalog,
        authorizer=_AllowAllAuthorizer(),
        uom=MagicMock(),
        uow=MagicMock(),
        settings=None,
    )


def _imports_for(snap: ReceiptImportSnapshot) -> MagicMock:
    imports = MagicMock()
    imports.get.return_value = snap
    imports.list_supplier_catalog_candidates.return_value = ()
    imports.list_pending_products.return_value = ()
    return imports


def _catalog_with_product() -> MagicMock:
    product = MagicMock(id=uuid4(), item_class=ITEM_CLASS_SUPPLY, base_uom="ea", presentation=None)
    catalog = MagicMock()
    catalog.find_active_product_by_exact_name.return_value = product
    catalog.find_active_supplier_item_for_product.return_value = None
    return catalog


@pytest.mark.parametrize(("raw_text", "expected_iva"), [(_IVA_LINE, Decimal("19")), (_PLAIN_LINE, None)])
def test_new_supplier_item_records_only_the_iva_the_receipt_printed(
    raw_text: str, expected_iva: Decimal | None
) -> None:
    ctx = _auth_context()
    snap = _snapshot(user_id=ctx.user_id, raw_text=raw_text)
    catalog = _catalog_with_product()

    result = _handler(catalog=catalog, imports=_imports_for(snap)).handle_for_import(
        context=ctx,
        receipt_import_id=snap.id,
    )

    assert result.items_created == 1
    request = catalog.create_item.call_args.kwargs["request"]
    assert request.iva_percent == expected_iva


def test_existing_supplier_item_without_iva_learns_it_from_receipt() -> None:
    ctx = _auth_context()
    snap = _snapshot(user_id=ctx.user_id, raw_text=_IVA_LINE)
    catalog = _catalog_with_product()
    catalog.find_active_supplier_item_for_product.return_value = MagicMock(
        id=uuid4(),
        supplier_sku=None,
        sack_weight=None,
        iva_percent=None,
    )

    _handler(catalog=catalog, imports=_imports_for(snap)).handle_for_import(
        context=ctx,
        receipt_import_id=snap.id,
    )

    catalog.create_item.assert_not_called()
    requests = [call.kwargs["request"] for call in catalog.update_item.call_args_list]
    assert [request.iva_percent for request in requests] == [Decimal("19")]


def test_existing_supplier_item_keeps_its_stored_iva() -> None:
    ctx = _auth_context()
    snap = _snapshot(user_id=ctx.user_id, raw_text=_IVA_LINE)
    catalog = _catalog_with_product()
    catalog.find_active_supplier_item_for_product.return_value = MagicMock(
        id=uuid4(),
        supplier_sku="VAC002",
        sack_weight=None,
        iva_percent=Decimal("5"),
    )

    _handler(catalog=catalog, imports=_imports_for(snap)).handle_for_import(
        context=ctx,
        receipt_import_id=snap.id,
    )

    requests = [call.kwargs["request"] for call in catalog.update_item.call_args_list]
    assert all(request.iva_percent is None for request in requests)


@pytest.mark.parametrize("value", [Decimal("-1"), Decimal("100.01")])
def test_create_body_rejects_iva_outside_zero_to_hundred(value: Decimal) -> None:
    with pytest.raises(pydantic.ValidationError):
        CreateInventoryItemRequestBody(reference_product_id=uuid4(), iva_percent=value)


def test_create_body_accepts_iva_percent() -> None:
    body = CreateInventoryItemRequestBody(reference_product_id=uuid4(), iva_percent=Decimal("19"))
    assert body.iva_percent == Decimal("19")


def test_update_body_treats_clear_iva_as_a_field_to_update() -> None:
    body = UpdateInventoryItemRequestBody(clear_iva_percent=True)
    assert body.clear_iva_percent is True


def test_update_body_still_rejects_an_empty_patch() -> None:
    with pytest.raises(pydantic.ValidationError):
        UpdateInventoryItemRequestBody()


def test_repository_iva_guard_accepts_range_and_none() -> None:
    assert _parse_iva_percent(None) is None
    assert _parse_iva_percent(Decimal("0")) == Decimal("0")
    assert _parse_iva_percent(Decimal("100")) == Decimal("100")


def test_repository_iva_guard_rejects_values_outside_range() -> None:
    with pytest.raises(InvalidIvaPercentError):
        _parse_iva_percent(Decimal("150"))
