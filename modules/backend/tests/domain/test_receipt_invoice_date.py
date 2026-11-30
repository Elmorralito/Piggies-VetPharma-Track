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


def test_agralba_fecha_and_expedicion_labels() -> None:
    assert parse_invoice_date(
        (
            "CLIENTE: AGROINVERSIONES RB S.A.S (CONTADO) FECHA: 2026/07/10",
            "NIT.: 901,907,649-1 VENCIMIENTO: 2026/07/10",
            "Fecha Expedición: 10/07/2026 16:47:14",
        )
    ) == date(2026, 7, 10)


def test_amerivet_fecha_colon_ymd() -> None:
    assert parse_invoice_date(("Fecha: 2026/07/16", "Fecha de Vencimiento:", "CREDITO 2026/07/17")) == date(2026, 7, 16)


def test_agropic_emision_or_dian() -> None:
    assert parse_invoice_date(
        (
            "Fecha de emision: 29/07/2026",
            "Fecha de vencimiento: 30/07/2026",
            "FECHA DIAN: 2026-07-29 11:03:48-05:00",
        )
    ) == date(2026, 7, 29)


def test_print_stamp_is_last_resort() -> None:
    assert parse_invoice_date(
        ("Fecha - Hora de Impresión: 23/06/2026 -  5:08:05p. m. ORIGINAL Página 1 de 1",)
    ) == date(2026, 6, 23)


def test_creation_iso_before_label_still_works() -> None:
    assert parse_invoice_date(("2026-06-12 Fecha y hora de creación",)) == date(2026, 6, 12)
