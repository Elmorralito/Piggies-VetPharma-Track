"""Confirm and receive handlers date receipt-backed orders by invoice date unless told otherwise."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from piggies_vetpharma_track.application.ports.purchase_order_line_receiver import (
    ReceiptValuation,
    ReceivePurchaseOrderLineRequest,
    ReceivePurchaseOrderLineResult,
)
from piggies_vetpharma_track.application.use_cases.manage_procurement import (
    ConfirmPurchaseOrderCommand,
    ConfirmPurchaseOrderHandler,
)
from piggies_vetpharma_track.application.use_cases.receive_purchase_order_line import (
    ReceivePurchaseOrderLineCommand,
    ReceivePurchaseOrderLineHandler,
)

_SHA256 = "b" * 64
_INVOICE_NOON = datetime(2026, 6, 13, 12, 0, tzinfo=UTC)
_TENANT = uuid4()


class _Uow:
    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


class _Authorizer:
    def assert_ledger_write(self, *_args: Any, **_kwargs: Any) -> None:
        return None


class _Repo:
    def __init__(self, *, po_number: str, invoice_date: date | None) -> None:
        self._order = SimpleNamespace(
            po_number=po_number,
            invoice_date=invoice_date,
            destination_site_id=uuid4(),
        )
        self.confirmed_at: datetime | None = None

    def get_purchase_order(self, **_kwargs: Any) -> Any:
        return self._order

    def confirm_purchase_order(self, *, confirmed_at: datetime, **_kwargs: Any) -> Any:
        self.confirmed_at = confirmed_at
        return self._order


def _confirm(*, po_number: str, invoice_date: date | None, confirmed_at: datetime | None) -> datetime:
    repo = _Repo(po_number=po_number, invoice_date=invoice_date)
    handler = ConfirmPurchaseOrderHandler(
        repo=repo,  # type: ignore[arg-type]
        authorizer=_Authorizer(),  # type: ignore[arg-type]
        uow=_Uow(),  # type: ignore[arg-type]
    )
    handler.handle(
        context=SimpleNamespace(tenant_id=_TENANT, user_id=uuid4()),  # type: ignore[arg-type]
        command=ConfirmPurchaseOrderCommand(purchase_order_id=uuid4(), confirmed_at=confirmed_at),
    )
    assert repo.confirmed_at is not None
    return repo.confirmed_at


def test_confirm_defaults_to_invoice_date_for_receipt_backed_order() -> None:
    assert _confirm(po_number=_SHA256, invoice_date=date(2026, 6, 13), confirmed_at=None) == _INVOICE_NOON


def test_confirm_explicit_time_wins_over_invoice_date() -> None:
    explicit = datetime(2026, 7, 1, 8, 0, tzinfo=UTC)
    assert _confirm(po_number=_SHA256, invoice_date=date(2026, 6, 13), confirmed_at=explicit) == explicit


def test_confirm_manual_order_uses_invoice_date_when_set() -> None:
    assert _confirm(po_number="PO-1", invoice_date=date(2026, 6, 13), confirmed_at=None) == _INVOICE_NOON


def test_confirm_manual_order_without_invoice_date_defaults_to_now() -> None:
    before = datetime.now(tz=UTC)
    result = _confirm(po_number="PO-1", invoice_date=None, confirmed_at=None)
    assert result >= before


class _Receiver:
    def __init__(self, *, po_number: str, invoice_date: date | None) -> None:
        self._dating = (po_number, invoice_date)
        self.received_at: datetime | None = None

    def get_line_order_dating(self, **_kwargs: Any) -> tuple[str, date | None]:
        return self._dating

    def receive(self, *, tenant_id: Any, request: ReceivePurchaseOrderLineRequest) -> ReceivePurchaseOrderLineResult:
        self.received_at = request.received_at
        return ReceivePurchaseOrderLineResult(uuid4(), uuid4(), uuid4())


class _Locations:
    def resolve_site_id(self, **_kwargs: Any) -> Any:
        return uuid4()


def _receive(*, po_number: str, invoice_date: date | None, received_at: datetime | None) -> datetime:
    receiver = _Receiver(po_number=po_number, invoice_date=invoice_date)
    handler = ReceivePurchaseOrderLineHandler(
        receiver=receiver,
        locations=_Locations(),  # type: ignore[arg-type]
        uow=_Uow(),  # type: ignore[arg-type]
    )
    handler.handle(
        tenant_id=_TENANT,
        command=ReceivePurchaseOrderLineCommand(
            purchase_order_line_id=uuid4(),
            bin_id=uuid4(),
            valuation=ReceiptValuation(quantity=Decimal(1), qty_uom="ea", unit_cost=Decimal(1), currency="USD"),
            lot_code="LOT-1",
            received_at=received_at,
        ),
    )
    assert receiver.received_at is not None
    return receiver.received_at


def test_receive_defaults_to_invoice_date_for_receipt_backed_order() -> None:
    assert _receive(po_number=_SHA256, invoice_date=date(2026, 6, 13), received_at=None) == _INVOICE_NOON


def test_receive_explicit_time_wins_over_invoice_date() -> None:
    explicit = datetime(2026, 7, 1, 8, 0, tzinfo=UTC)
    assert _receive(po_number=_SHA256, invoice_date=date(2026, 6, 13), received_at=explicit) == explicit


def test_receive_manual_order_uses_invoice_date_when_set() -> None:
    assert _receive(po_number="PO-1", invoice_date=date(2026, 6, 13), received_at=None) == _INVOICE_NOON


def test_receive_manual_order_without_invoice_date_defaults_to_now() -> None:
    before = datetime.now(tz=UTC)
    assert _receive(po_number="PO-1", invoice_date=None, received_at=None) >= before
