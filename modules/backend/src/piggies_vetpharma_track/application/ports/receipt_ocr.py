"""OCR port. The default adapter does not call a network service."""

from __future__ import annotations

from typing import Protocol


class ReceiptPageOcr(Protocol):
    """Read one page when embedded text is too thin to assemble."""

    def read_page(self, *, page_number: int, pdf: bytes) -> str | None:
        """Return page text, or ``None`` when OCR is unavailable."""


class UnavailableReceiptOcr:
    """Records that OCR is required and supplies no replacement text."""

    def read_page(self, *, page_number: int, pdf: bytes) -> str | None:  # pylint: disable=useless-return
        """Return no text. The page stays marked as needing OCR."""
        del page_number, pdf
        return None
