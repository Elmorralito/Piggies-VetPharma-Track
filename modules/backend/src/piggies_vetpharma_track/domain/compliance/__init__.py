"""Veterinary compliance: VFD authorization, dose limits, withdrawal (FR-8.x)."""

from piggies_vetpharma_track.domain.compliance.dose import (
    DOSE_LIMIT_COMPARATOR,
    assert_dose_uom_matches,
    assert_dose_within_limit,
    is_dose_approaching_limit,
    net_consumed_dose,
    normalize_uom,
)
from piggies_vetpharma_track.domain.compliance.errors import (
    AnimalGroupNotFoundError,
    ComplianceDomainError,
    DoseLimitExceededError,
    DoseUomMismatchError,
    DuplicateAnimalGroupCodeError,
    VfdAlreadyRevokedError,
    VfdAuthorizationRequiredError,
    VfdEvidenceNotFoundError,
    VfdNotApplicableError,
    VfdNotFoundError,
)
from piggies_vetpharma_track.domain.compliance.vfd_validity import (
    VfdSnapshot,
    assert_vfd_applicable_at,
)
from piggies_vetpharma_track.domain.compliance.withdrawal import (
    TreatmentFact,
    WithdrawalClearance,
    derive_withdrawal_clearance,
    is_vfd_expiring_soon,
)

__all__ = [
    "AnimalGroupNotFoundError",
    "ComplianceDomainError",
    "DOSE_LIMIT_COMPARATOR",
    "DoseLimitExceededError",
    "DoseUomMismatchError",
    "DuplicateAnimalGroupCodeError",
    "TreatmentFact",
    "VfdAlreadyRevokedError",
    "VfdAuthorizationRequiredError",
    "VfdEvidenceNotFoundError",
    "VfdNotApplicableError",
    "VfdNotFoundError",
    "VfdSnapshot",
    "WithdrawalClearance",
    "assert_dose_uom_matches",
    "assert_dose_within_limit",
    "assert_vfd_applicable_at",
    "derive_withdrawal_clearance",
    "is_dose_approaching_limit",
    "is_vfd_expiring_soon",
    "net_consumed_dose",
    "normalize_uom",
]
