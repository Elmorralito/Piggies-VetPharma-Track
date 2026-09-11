"""Ration inclusion rules (FR-2.5)."""

from decimal import Decimal

# Approved constraint for a version: sum of ration_line.pct_inclusion must equal this.
APPROVED_INCLUSION_TOTAL = Decimal("100")
