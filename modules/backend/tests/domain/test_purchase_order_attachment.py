from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.procurement.attachment import (
    CONTENT_TYPE_JPEG,
    CONTENT_TYPE_PDF,
    CONTENT_TYPE_PNG,
    CONTENT_TYPE_WEBP,
    MAX_ATTACHMENT_BYTES,
    normalize_attachment_filename,
    sniff_content_type,
    validate_attachment,
)
from piggies_vetpharma_track.domain.procurement.errors import InvalidAttachmentError

PDF = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj\n"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (PDF, CONTENT_TYPE_PDF),
        (b"\xff\xd8\xff\xe0\x00\x10JFIF", CONTENT_TYPE_JPEG),
        (PNG, CONTENT_TYPE_PNG),
        (b"RIFF\x24\x00\x00\x00WEBPVP8 ", CONTENT_TYPE_WEBP),
        (b"MZ\x90\x00\x03", None),
        (b"plain text receipt", None),
        (b"RIFF\x24\x00\x00\x00WAVEfmt ", None),
    ],
)
def test_sniff_content_type(data: bytes, expected: str | None) -> None:
    assert sniff_content_type(data) == expected


def test_validate_attachment_uses_sniffed_type_not_extension() -> None:
    filename, content_type = validate_attachment(filename="factura.png", data=PDF)
    assert filename == "factura.png"
    assert content_type == CONTENT_TYPE_PDF


@pytest.mark.parametrize(
    "data",
    [b"", b"MZ\x90\x00 not a receipt", PDF + b"\x00" * MAX_ATTACHMENT_BYTES],
)
def test_validate_attachment_rejects_empty_unknown_or_oversize(data: bytes) -> None:
    with pytest.raises(InvalidAttachmentError):
        validate_attachment(filename="x.pdf", data=data)


def test_normalize_filename_strips_paths_and_control_chars() -> None:
    assert normalize_attachment_filename("C:\\fakepath\\BIO 20267.pdf") == "BIO 20267.pdf"
    assert normalize_attachment_filename("../../etc/re\x00ceipt.pdf") == "receipt.pdf"
    assert len(normalize_attachment_filename("a" * 400 + ".pdf")) == 255


@pytest.mark.parametrize("name", ["", "   ", "dir/", "\x01\x02"])
def test_normalize_filename_rejects_blank(name: str) -> None:
    with pytest.raises(InvalidAttachmentError):
        normalize_attachment_filename(name)
