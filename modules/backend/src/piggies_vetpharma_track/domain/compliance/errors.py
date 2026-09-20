"""Compliance domain errors (FR-8.x)."""

from __future__ import annotations

from typing import Any


class ComplianceDomainError(Exception):
    """Base compliance rule failure."""

    error_code: str = "COMPLIANCE_DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class VfdAuthorizationRequiredError(ComplianceDomainError):
    """VFD-controlled item consumed without a usable authorization (FR-8.1 → 403)."""

    error_code = "VFD_AUTHORIZATION_REQUIRED"


class VfdNotApplicableError(ComplianceDomainError):
    """Provided VFD is missing, revoked, expired, or mismatched (FR-8.1 → 403)."""

    error_code = "VFD_NOT_APPLICABLE"


class DoseLimitExceededError(ComplianceDomainError):
    """Requested consumption would exceed the VFD dose limit (FR-8.2 → 422)."""

    error_code = "DOSE_LIMIT_EXCEEDED"


class DoseUomMismatchError(ComplianceDomainError):
    """Consumption UoM does not match the VFD dose UoM (FR-8.2 → 422)."""

    error_code = "DOSE_UOM_MISMATCH"


class AnimalGroupNotFoundError(ComplianceDomainError):
    """Animal group missing for the tenant (FR-8.3 → 404)."""

    error_code = "ANIMAL_GROUP_NOT_FOUND"


class VfdEvidenceNotFoundError(ComplianceDomainError):
    """No ledger evidence for the requested VFD consumption (NFR-4.2 → 404)."""

    error_code = "VFD_EVIDENCE_NOT_FOUND"


class VfdNotFoundError(ComplianceDomainError):
    """VFD row missing for the tenant (→ 404)."""

    error_code = "VFD_NOT_FOUND"

    def __init__(self, message: str = "VFD not found in tenant") -> None:
        super().__init__(message)


class VfdAlreadyRevokedError(ComplianceDomainError):
    """Revoke attempted on a VFD that already has revoked_at (→ 409)."""

    error_code = "VFD_ALREADY_REVOKED"

    def __init__(self, message: str = "VFD is already revoked") -> None:
        super().__init__(message)


class DuplicateAnimalGroupCodeError(ComplianceDomainError):
    """Animal group code already used at the site (→ 409)."""

    error_code = "DUPLICATE_ANIMAL_GROUP_CODE"

    def __init__(
        self,
        message: str = "Animal group code already exists at site",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
