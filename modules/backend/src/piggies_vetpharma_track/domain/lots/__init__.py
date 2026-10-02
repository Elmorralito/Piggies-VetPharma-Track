"""Lots domain: inventory lots and FEFO-related rules."""

from piggies_vetpharma_track.domain.lots.errors import (
    ExplicitLotNotAllowedError,
    ExplicitLotRequiredError,
    InsufficientStockError,
    LotDomainError,
    MedicalLotExpiryRequiredError,
)
from piggies_vetpharma_track.domain.lots.expiry import require_medical_lot_expiry
from piggies_vetpharma_track.domain.lots.fefo import (
    FefoAllocation,
    LotAvailability,
    allocate_fefo,
    allocate_single_lot,
    fefo_sort_key,
)
from piggies_vetpharma_track.domain.lots.near_expiry import is_nearing_expiry

__all__ = [
    "ExplicitLotNotAllowedError",
    "ExplicitLotRequiredError",
    "FefoAllocation",
    "InsufficientStockError",
    "LotAvailability",
    "LotDomainError",
    "MedicalLotExpiryRequiredError",
    "allocate_fefo",
    "allocate_single_lot",
    "fefo_sort_key",
    "is_nearing_expiry",
    "require_medical_lot_expiry",
]
