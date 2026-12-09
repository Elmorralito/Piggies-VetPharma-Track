"""Unit tests for staging receipt pending products and materializing them on PO approval."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.procurement import (
    PurchaseOrderDetail,
    PurchaseOrderLineInput,
)
from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    ExtractionSummary,
    LineFragmentWrite,
    PendingProductProposalSnapshot,
    PendingProductProposalWrite,
    ReceiptImportSnapshot,
    StoredDocument,
)
from piggies_vetpharma_track.application.ports.reference_product import ReferenceProductSnapshot
from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    _REASON_STAGED_NEW_PRODUCT,
    _report,
)
from piggies_vetpharma_track.application.use_cases.manage_procurement import (
    ConfirmPurchaseOrderCommand,
    ConfirmPurchaseOrderHandler,
)
from piggies_vetpharma_track.application.use_cases.materialize_receipt_pending_products import (
    materialize_pending_products,
)
from piggies_vetpharma_track.application.use_cases.provision_receipt_catalog import (
    ProvisionReceiptCatalogHandler,
)
from piggies_vetpharma_track.application.use_cases.stage_receipt_pending_product import (
    StageReceiptPendingProductCommand,
    StageReceiptPendingProductHandler,
)
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportStateConflictError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import STATE_NEEDS_REVIEW
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import MerchandiseLine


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


def _snapshot(
    *,
    tenant_id,
    user_id,
    state: str = STATE_NEEDS_REVIEW,
    sha256: str = "a" * 64,
) -> ReceiptImportSnapshot:
    import_id = uuid4()
    return ReceiptImportSnapshot(
        id=import_id,
        supplier_id=uuid4(),
        destination_site_id=uuid4(),
        destination_barn_id=uuid4(),
        destination_bin_id=None,
        intake_context="general",
        created_by_user_id=user_id,
        state=state,
        uploaded_at=datetime.now(UTC),
        document=StoredDocument(
            bundle_id=uuid4(),
            storage_key="ri/test/doc.pdf",
            sha256=sha256,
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
            lines=(
                LineFragmentWrite(
                    page_number=1,
                    line_index=0,
                    raw_text="1 IVERMECTINA 500 ML 2 45.000,00 90.000,00",
                    continuation=False,
                ),
            ),
        ),
    )


def _proposal(
    *,
    receipt_import_id,
    user_id,
    line_index: int = 0,
    name: str = "Ivermectina 1% 500ml",
    item_class: str = "medical_product",
    requires_vfd: bool = True,
) -> PendingProductProposalSnapshot:
    return PendingProductProposalSnapshot(
        id=uuid4(),
        receipt_import_id=receipt_import_id,
        line_index=line_index,
        raw_text="2 IVERMECTINA 1% 500ML 45000",
        name=name,
        item_class=item_class,
        base_uom="ea",
        sack_weight=None,
        bulk_density=None,
        requires_vfd=requires_vfd,
        withdrawal_days=28,
        storage_condition="refrigerated",
        active_ingredient="Ivermectin",
        qty_ordered=Decimal("2"),
        qty_uom="ea",
        unit_cost=Decimal("45000"),
        currency="COP",
        status="pending",
        materialized_product_id=None,
        materialized_item_id=None,
        created_by_user_id=user_id,
        created_at=datetime.now(UTC),
    )


def test_stage_pending_product_persists_proposal_without_catalog_writes() -> None:
    ctx = _auth_context()
    snap = _snapshot(tenant_id=ctx.tenant_id, user_id=ctx.user_id)
    expected = _proposal(receipt_import_id=snap.id, user_id=ctx.user_id)

    imports = MagicMock()
    imports.get.return_value = snap
    imports.list_supplier_catalog_candidates.return_value = ()
    imports.upsert_pending_product.return_value = expected
    uow = MagicMock()

    handler = StageReceiptPendingProductHandler(
        imports=imports,
        authorizer=_AllowAllAuthorizer(),  # type: ignore[arg-type]
        uow=uow,
    )
    saved = handler.handle(
        context=ctx,
        command=StageReceiptPendingProductCommand(
            receipt_import_id=snap.id,
            line_index=0,
            name="Ivermectina 1% 500ml",
            item_class="medical_product",
            base_uom="ea",
            requires_vfd=True,
            withdrawal_days=28,
            storage_condition="refrigerated",
            active_ingredient="Ivermectin",
        ),
    )

    assert saved == expected
    uow.commit.assert_called_once()
    call_kwargs = imports.upsert_pending_product.call_args.kwargs
    proposal_write: PendingProductProposalWrite = call_kwargs["proposal"]
    assert proposal_write.name == "Ivermectina 1% 500ml"
    assert proposal_write.item_class == "medical_product"
    assert proposal_write.requires_vfd is True
    assert proposal_write.withdrawal_days == 28


def test_stage_pending_product_rejects_invalid_line_index() -> None:
    ctx = _auth_context()
    snap = _snapshot(tenant_id=ctx.tenant_id, user_id=ctx.user_id)
    imports = MagicMock()
    imports.get.return_value = snap
    uow = MagicMock()

    handler = StageReceiptPendingProductHandler(
        imports=imports,
        authorizer=_AllowAllAuthorizer(),  # type: ignore[arg-type]
        uow=uow,
    )
    with pytest.raises(ReceiptImportStateConflictError):
        handler.handle(
            context=ctx,
            command=StageReceiptPendingProductCommand(
                receipt_import_id=snap.id,
                line_index=9,
                name="Unknown Product",
            ),
        )
    uow.commit.assert_not_called()


def test_draft_line_report_marks_staged_proposals() -> None:
    prop = _proposal(receipt_import_id=uuid4(), user_id=uuid4(), line_index=0, name="Staged Med")
    parsed = (
        MerchandiseLine(
            page_number=1,
            line_index=0,
            raw_text="2 RAW OCR LINE 45000",
            description="RAW OCR LINE",
            quantity=Decimal("2"),
            unit_cost=Decimal("45000"),
        ),
    )
    rows = _report(parsed, {}, pending_by_line={0: prop})
    assert len(rows) == 1
    assert rows[0].reason == _REASON_STAGED_NEW_PRODUCT
    assert rows[0].description == "Staged Med"
    assert rows[0].suggested_item_class == "medical_product"
    assert rows[0].matched_item_id is None


def test_materialize_pending_products_creates_product_item_and_appends_po_lines() -> None:
    tenant_id = uuid4()
    actor_id = uuid4()
    po_id = uuid4()
    supplier_id = uuid4()
    po_sha = "b" * 64
    prop = _proposal(receipt_import_id=uuid4(), user_id=actor_id, line_index=0)

    created_product = ReferenceProductSnapshot(
        id=uuid4(),
        code="RCP-1234ABCD",
        name=prop.name,
        item_class="medical_product",
        base_uom="ea",
        is_active=True,
    )
    created_item = MagicMock(id=uuid4())

    imports = MagicMock()
    imports.list_pending_products_by_document_sha256.return_value = (prop,)
    imports.list_supplier_catalog_candidates.return_value = ()
    orders = MagicMock()
    catalog = MagicMock()
    catalog.list_active_product_names.return_value = ()
    catalog.create_product.return_value = created_product
    catalog.create_item.return_value = created_item

    result = materialize_pending_products(
        tenant_id=tenant_id,
        actor_user_id=actor_id,
        purchase_order_id=po_id,
        po_number=po_sha,
        supplier_id=supplier_id,
        existing_line_numbers=(1,),
        imports=imports,
        orders=orders,
        catalog=catalog,
    )

    assert result == (prop,)
    catalog.create_product.assert_called_once()
    product_req = catalog.create_product.call_args.kwargs["request"]
    assert product_req.medical is not None
    assert product_req.medical.requires_vfd is True
    assert product_req.medical.withdrawal_days == 28
    catalog.create_item.assert_called_once()
    orders.append_draft_lines.assert_called_once()
    appended: tuple[PurchaseOrderLineInput, ...] = orders.append_draft_lines.call_args.kwargs["lines"]
    assert len(appended) == 1
    assert appended[0].line_number == 2
    assert appended[0].item_id == created_item.id
    imports.mark_pending_product_materialized.assert_called_once_with(
        tenant_id=tenant_id,
        proposal_id=prop.id,
        product_id=created_product.id,
        item_id=created_item.id,
    )


def test_materialize_pending_products_reuses_existing_product_by_name() -> None:
    tenant_id = uuid4()
    actor_id = uuid4()
    po_id = uuid4()
    supplier_id = uuid4()
    prop = _proposal(receipt_import_id=uuid4(), user_id=actor_id, name="Ivermectina 1% 500ml")
    existing_prod = ReferenceProductSnapshot(
        id=uuid4(),
        code="MED-001",
        name="IVERMECTINA 1% 500ML",
        item_class="medical_product",
        base_uom="ea",
        is_active=True,
    )

    imports = MagicMock()
    imports.list_pending_products_by_document_sha256.return_value = (prop,)
    imports.list_supplier_catalog_candidates.return_value = ()
    orders = MagicMock()
    catalog = MagicMock()
    catalog.list_active_product_names.return_value = ((existing_prod.id, existing_prod.name),)
    catalog.get_product.return_value = existing_prod
    catalog.create_item.return_value = MagicMock(id=uuid4())

    materialize_pending_products(
        tenant_id=tenant_id,
        actor_user_id=actor_id,
        purchase_order_id=po_id,
        po_number="c" * 64,
        supplier_id=supplier_id,
        existing_line_numbers=(),
        imports=imports,
        orders=orders,
        catalog=catalog,
    )

    catalog.create_product.assert_not_called()
    catalog.get_product.assert_called_once_with(tenant_id=tenant_id, product_id=existing_prod.id)
    orders.append_draft_lines.assert_called_once()


def test_confirm_po_materializes_pending_products_before_confirming() -> None:
    ctx = _auth_context()
    po_id = uuid4()
    supplier_id = uuid4()
    site_id = uuid4()
    po_sha = "d" * 64
    prop = _proposal(receipt_import_id=uuid4(), user_id=ctx.user_id)

    draft_po = PurchaseOrderDetail(
        id=po_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        po_number=po_sha,
        confirmed_at=None,
        status="DRAFT",
        lines=(),
    )
    confirmed_po = PurchaseOrderDetail(
        id=po_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        po_number=po_sha,
        confirmed_at=datetime.now(UTC),
        status="CONFIRMED",
        lines=(),
    )

    call_order: list[str] = []
    repo = MagicMock()
    repo.get_purchase_order.return_value = draft_po
    repo.append_draft_lines.side_effect = lambda **_kw: call_order.append("append_draft_lines")
    repo.confirm_purchase_order.side_effect = lambda **_kw: call_order.append("confirm_purchase_order") or confirmed_po

    imports = MagicMock()
    imports.list_pending_products_by_document_sha256.return_value = (prop,)
    imports.list_supplier_catalog_candidates.return_value = ()

    catalog = MagicMock()
    catalog.list_active_product_names.return_value = ()
    catalog.create_product.return_value = ReferenceProductSnapshot(
        id=uuid4(),
        code="RCP-9999",
        name=prop.name,
        item_class="medical_product",
        base_uom="ea",
        is_active=True,
    )
    catalog.create_item.return_value = MagicMock(id=uuid4())

    uow = MagicMock()
    handler = ConfirmPurchaseOrderHandler(
        repo=repo,
        authorizer=_AllowAllAuthorizer(),  # type: ignore[arg-type]
        uow=uow,
        imports=imports,
        catalog=catalog,
    )
    res = handler.handle(context=ctx, command=ConfirmPurchaseOrderCommand(purchase_order_id=po_id))

    assert res.status == "CONFIRMED"
    assert call_order == ["append_draft_lines", "confirm_purchase_order"]
    uow.commit.assert_called_once()


def test_bulk_catalog_provision_skips_staged_pending_product_lines() -> None:
    ctx = _auth_context()
    snap = _snapshot(tenant_id=ctx.tenant_id, user_id=ctx.user_id)
    staged = _proposal(receipt_import_id=snap.id, user_id=ctx.user_id, line_index=0)

    imports = MagicMock()
    imports.get.return_value = snap
    imports.list_supplier_catalog_candidates.return_value = ()
    imports.list_pending_products.return_value = (staged,)
    orders = MagicMock()
    orders.find_purchase_order_by_number.return_value = None
    catalog = MagicMock()
    uom = MagicMock()
    uow = MagicMock()

    handler = ProvisionReceiptCatalogHandler(
        imports=imports,
        orders=orders,
        catalog=catalog,
        authorizer=_AllowAllAuthorizer(),  # type: ignore[arg-type]
        uom=uom,
        uow=uow,
    )
    res = handler.handle_for_import(context=ctx, receipt_import_id=snap.id)

    assert res.products_created == 0
    assert res.lines_registered == 0
    catalog.create_product.assert_not_called()
    catalog.create_item.assert_not_called()


def test_confirm_po_rolls_back_atomically_when_confirm_fails() -> None:
    ctx = _auth_context()
    po_id = uuid4()
    supplier_id = uuid4()
    site_id = uuid4()
    po_sha = "e" * 64
    prop = _proposal(receipt_import_id=uuid4(), user_id=ctx.user_id)

    draft_po = PurchaseOrderDetail(
        id=po_id,
        supplier_id=supplier_id,
        destination_site_id=site_id,
        po_number=po_sha,
        confirmed_at=None,
        status="DRAFT",
        lines=(),
    )

    repo = MagicMock()
    repo.get_purchase_order.return_value = draft_po
    repo.confirm_purchase_order.side_effect = RuntimeError("confirm failed")

    imports = MagicMock()
    imports.list_pending_products_by_document_sha256.return_value = (prop,)
    imports.list_supplier_catalog_candidates.return_value = ()

    catalog = MagicMock()
    catalog.list_active_product_names.return_value = ()
    catalog.create_product.return_value = ReferenceProductSnapshot(
        id=uuid4(),
        code="RCP-8888",
        name=prop.name,
        item_class="medical_product",
        base_uom="ea",
        is_active=True,
    )
    catalog.create_item.return_value = MagicMock(id=uuid4())

    uow = MagicMock()
    handler = ConfirmPurchaseOrderHandler(
        repo=repo,
        authorizer=_AllowAllAuthorizer(),  # type: ignore[arg-type]
        uow=uow,
        imports=imports,
        catalog=catalog,
    )
    with pytest.raises(RuntimeError, match="confirm failed"):
        handler.handle(context=ctx, command=ConfirmPurchaseOrderCommand(purchase_order_id=po_id))

    uow.rollback.assert_called_once()
    uow.commit.assert_not_called()
