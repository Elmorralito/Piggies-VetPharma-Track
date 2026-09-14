"""VFD dose accumulation and limit checks (FR-8.2 / DEC-3).

v1 decision (DEC-3): reaching exactly ``dose_limit`` is legal; reject only when
``already_consumed + requested > dose_limit``.

v1 decision (DEC-2): dose scope is the animal group recorded on the VFD row
(stable ``animal_group_id``); animal-level attribution is out of v1.
"""

from __future__ import annotations

from decimal import Decimal

from piggies_vetpharma_track.domain.compliance.errors import (
    DoseLimitExceededError,
    DoseUomMismatchError,
)

# DEC-3: exact equality is allowed.
DOSE_LIMIT_COMPARATOR = "gt"


def normalize_uom(value: str) -> str:
    """Canonical UoM comparison form (trim + case-fold)."""
    return value.strip().casefold()


def assert_dose_uom_matches(*, request_uom: str, vfd_dose_uom: str) -> None:
    """Require consumption quantity UoM to match the VFD dose UoM."""
    if normalize_uom(request_uom) != normalize_uom(vfd_dose_uom):
        raise DoseUomMismatchError(
            "Consumption quantity_uom must match the VFD dose_uom",
            details={
                "quantity_uom": request_uom.strip(),
                "dose_uom": vfd_dose_uom.strip(),
            },
        )


def net_consumed_dose(*, signed_ledger_quantities: list[Decimal]) -> Decimal:
    """Derive net consumed dose from signed ledger rows for one VFD.

    Consumption rows are negative; offsetting corrections are positive. Net
    consumed is the negation of the sum (zero or positive).
    """
    total = sum(signed_ledger_quantities, Decimal("0"))
    return -total


def assert_dose_within_limit(
    *,
    already_consumed: Decimal,
    requested: Decimal,
    dose_limit: Decimal,
) -> None:
    """Reject when the request would push net consumption past the limit."""
    if requested <= 0:
        raise ValueError("requested dose must be positive")
    if dose_limit < 0:
        raise ValueError("dose_limit must be non-negative")
    projected = already_consumed + requested
    if projected > dose_limit:
        raise DoseLimitExceededError(
            "VFD dose limit would be exceeded",
            details={
                "already_consumed": str(already_consumed),
                "requested": str(requested),
                "projected": str(projected),
                "dose_limit": str(dose_limit),
                "comparator": DOSE_LIMIT_COMPARATOR,
            },
        )


def is_dose_approaching_limit(
    *,
    consumed: Decimal,
    dose_limit: Decimal,
    threshold_ratio: Decimal,
) -> bool:
    """True when consumed/limit has reached the configured approaching ratio."""
    if dose_limit <= 0:
        return False
    if threshold_ratio <= 0 or threshold_ratio > 1:
        raise ValueError("threshold_ratio must be in (0, 1]")
    return (consumed / dose_limit) >= threshold_ratio
