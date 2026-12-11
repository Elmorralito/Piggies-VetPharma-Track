"""Recognise product rows whose IVA or discount is a percent column, for the Kev triage prompt.

The merchandise parser reads those columns. Kev must not reject such a row as a tax summary just
because the row names the tax.
"""

from __future__ import annotations

import re

# A ``19%`` / ``0,00 %`` column (IVA or discount) printed inside a product row.
_PERCENT_COLUMN_RE = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,]\d+)?\s*%")
# A row that starts with a tax or discount label is a summary or charge line, not a product row.
_LEADING_TAX_OR_DISCOUNT_RE = re.compile(
    r"^\s*(?:iva|impuesto|tax|retenci[oó]n|retefuente|reteiva|reteica|descuento|discount|dto\b|desc\b)",
    re.IGNORECASE,
)
_PRODUCT_ALPHA_RE = re.compile(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}")


def is_tax_column_product(text: str) -> bool:
    """Whether a row is a product that prints its IVA or discount as a percent column.

    Such a row reads like ``1 CODE NAME UND 5 12.000 19% 71.400``. It is merchandise even though it
    names the tax. A tax summary (``IVA 5% $ 11.184,14``) or a discount label is not: it leads with the
    tax word and has too few words to be a product name.

    Args:
        text: Raw OCR text of one receipt line.

    Returns:
        True when the row is a product row carrying a percent tax or discount column.
    """
    stripped = text.strip()
    if _LEADING_TAX_OR_DISCOUNT_RE.match(stripped) or not _PERCENT_COLUMN_RE.search(stripped):
        return False
    if len(_PRODUCT_ALPHA_RE.findall(stripped)) < 2:
        return False
    return len(re.findall(r"\d[\d.,]*", stripped)) >= 3


def tax_column_instruction(text: str) -> str:
    """Return the Kev note for a product row whose IVA or discount is a column.

    Args:
        text: Raw OCR text of one receipt line.

    Returns:
        The extra instruction text, or an empty string when the row is not such a product row.
    """
    if not is_tax_column_product(text):
        return ""
    return (
        " The row prints its IVA % or discount % as a column. That is still a product row "
        "(merchandise_item), not a tax_or_retention summary."
    )
