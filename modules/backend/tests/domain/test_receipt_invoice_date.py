"""Invoice issue-date parsing from Colombian electronic-invoice OCR lines."""

from __future__ import annotations

from datetime import date

from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import parse_invoice_date


def test_ivanagro_creation_label_on_next_line() -> None:
    assert parse_invoice_date(
        (
            "Fecha y Hora de la Creación:",
            "23/06/2026 - 16:31:50",
            "FACTURA ELECTRONICA DE VENTA No: FERI---- 1880612",
            "RAZON SOCIAL: NIT: FECHA FACTURA",
            "AGROINVERSIONES RB S.A.S 901907649-1 2026 06 23",
        )
    ) == date(2026, 6, 23)


def test_fecha_factura_spaced_ymd_when_no_creation() -> None:
    assert parse_invoice_date(
        (
            "RAZON SOCIAL: NIT: FECHA FACTURA",
            "AGROINVERSIONES RB S.A.S 901907649-1 2026 06 23",
        )
    ) == date(2026, 6, 23)


def test_expedition_still_preferred() -> None:
    assert parse_invoice_date(("Expedición 12/06/2026, 10:53", "Generación 12/06/2026, 10:53")) == date(2026, 6, 12)


def test_bioaditivos_expedition_with_time() -> None:
    assert parse_invoice_date(
        (
            "Expedición 23/10/2026, 09:40",
            "Generación 23/10/2026, 09:40",
            "Fecha y hora Factura",
            "Vencimiento 24/10/2026",
        )
    ) == date(2026, 10, 23)


def test_print_stamp_is_last_resort() -> None:
    assert parse_invoice_date(
        ("Fecha - Hora de Impresión: 23/06/2026 -  5:08:05p. m. ORIGINAL Página 1 de 1",)
    ) == date(2026, 6, 23)


def test_creation_iso_before_label_still_works() -> None:
    assert parse_invoice_date(("2026-06-12 Fecha y hora de creación",)) == date(2026, 6, 12)
