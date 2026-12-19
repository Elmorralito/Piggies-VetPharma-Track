import { getActiveMessages } from "../i18n/activeLocale.ts";

export type ApiErrorBody = {
  error: {
    error_code: string;
    message: string;
    details?: Record<string, unknown>;
    correlation_id?: string;
  };
};

export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly details: Record<string, unknown>;
  readonly correlationId: string;

  constructor(status: number, body: ApiErrorBody) {
    super(body.error.message);
    this.name = "ApiClientError";
    this.status = status;
    this.errorCode = body.error.error_code;
    this.details = body.error.details ?? {};
    this.correlationId =
      typeof body.error.correlation_id === "string" ? body.error.correlation_id.trim() : "";
  }
}

/** Map backend error_code to operator-facing guidance. */
export function guidanceForError(errorCode: string): string {
  const mapped = mappedGuidance(errorCode);
  return mapped ?? getActiveMessages().errors.defaultGuidance;
}

/** True when we have locale-specific copy for this backend error_code. */
export function hasMappedErrorGuidance(errorCode: string): boolean {
  return mappedGuidance(errorCode) !== null;
}

function mappedGuidance(errorCode: string): string | null {
  const e = getActiveMessages().errors;
  switch (errorCode) {
    case "VFD_AUTHORIZATION_REQUIRED":
    case "VFD_NOT_APPLICABLE":
      return e.vfdAuthorizationRequired;
    case "DOSE_LIMIT_EXCEEDED":
      return e.doseLimitExceeded;
    case "STALE_VERSION":
      return e.staleVersion;
    case "INSIGHTS_SCOPE_FORBIDDEN":
      return e.insightsScopeForbidden;
    case "INSIGHTS_COST_FORBIDDEN":
      return e.insightsCostForbidden;
    case "INSIGHTS_FEATURE_DISABLED":
      return e.insightsFeatureDisabled;
    case "INSIGHTS_INVALID_QUERY":
      return e.insightsInvalidQuery;
    case "INSIGHTS_RANGE_TOO_LARGE":
      return e.insightsRangeTooLarge;
    case "INVALID_INSIGHTS_SETTING":
      return e.invalidInsightsSetting;
    case "IDEMPOTENCY_KEY_CONFLICT":
      return e.idempotencyKeyConflict;
    case "INSUFFICIENT_STOCK":
      return e.insufficientStock;
    case "LEDGER_TRANSACTION_NOT_FOUND":
      return e.ledgerTransactionNotFound;
    case "LEDGER_ALREADY_CORRECTED":
      return e.ledgerAlreadyCorrected;
    case "CORRECTION_QUANTITY_MISMATCH":
      return e.correctionQuantityMismatch;
    case "LINKED_CORRECTION_REQUIRED":
      return e.linkedCorrectionRequired;
    case "AUTHORIZATION_DENIED":
    case "FORBIDDEN":
      return e.forbiddenGuidance;
    case "PEN_BIN_HIERARCHY_DISABLED":
      return e.penBinHierarchyDisabled;
    case "MODULE_DISABLED":
      return e.moduleDisabled;
    case "VARIANCE_WITHIN_TOLERANCE":
      return e.varianceWithinTolerance;
    case "COUNT_DISTINCT_APPROVER_REQUIRED":
      return e.countDistinctApproverRequired;
    case "DUPLICATE_USER_EMAIL":
      return e.duplicateUserEmail;
    case "USER_NOT_FOUND":
      return e.userNotFound;
    case "CANNOT_DEACTIVATE_SELF":
      return e.cannotDeactivateSelf;
    case "CANNOT_DEACTIVATE_LAST_ADMIN":
      return e.cannotDeactivateLastAdmin;
    case "PASSWORD_CHANGE_NOT_ALLOWED":
      return e.passwordChangeNotAllowed;
    case "SESSION_IDLE_TIMEOUT":
      return e.sessionIdleTimeout;
    case "MEMBERSHIP_INACTIVE":
      return e.membershipInactive;
    case "SESSION_REVOKE_FAILED":
      return e.sessionRevokeFailed;
    case "VALIDATION_ERROR":
      return e.validationError;
    case "DUPLICATE_LOCATION_CODE":
      return e.duplicateLocationCode;
    case "LOCATION_NOT_FOUND":
      return e.locationNotFound;
    case "INVALID_CREDENTIALS":
      return e.invalidCredentials;
    case "DUPLICATE_INVENTORY_ITEM_CODE":
      return e.duplicateInventoryItemCode;
    case "DUPLICATE_REFERENCE_PRODUCT_CODE":
      return e.duplicateReferenceProductCode;
    case "DUPLICATE_REFERENCE_PRODUCT_NAME":
      return e.duplicateReferenceProductName;
    case "DUPLICATE_UOM_CODE":
      return e.duplicateUomCode;
    case "ATTACHMENT_INVALID":
      return e.attachmentInvalid;
    case "ATTACHMENT_NOT_FOUND":
      return e.attachmentNotFound;
    case "INVALID_SUPPLIER_CONTACT":
      return e.invalidSupplierContact;
    case "DUPLICATE_SUPPLIER_IDENTIFIER_TYPE":
      return e.duplicateSupplierIdentifierType;
    case "INVALID_STAGE_APPLICABILITY":
      return e.invalidStageApplicability;
    case "DUPLICATE_PRODUCTION_STAGE":
      return e.duplicateProductionStage;
    case "INVALID_PRODUCTION_STAGE":
      return e.invalidProductionStage;
    case "UNKNOWN_SUPPLIER_IDENTIFIER_TYPE":
      return e.unknownSupplierIdentifierType;
    case "INACTIVE_SUPPLIER_IDENTIFIER_TYPE":
      return e.inactiveSupplierIdentifierType;
    case "INVALID_SUPPLIER_IDENTIFIER_TYPE":
      return e.invalidSupplierIdentifierType;
    case "INVALID_SUPPLIER_IDENTIFICATION_NUMBER":
      return e.invalidSupplierIdentificationNumber;
    case "CATALOG_IN_USE":
      return e.catalogInUse;
    case "CATALOG_REPOINT_INVALID":
      return e.catalogRepointInvalid;
    case "SUPPLIER_IN_USE":
      return e.supplierInUse;
    case "LOCAL_RATE_LIMITED":
    case "RATE_LIMITED":
      return e.localRateLimitedGuidance;
    case "UNAUTHORIZED":
      return e.unauthorizedGuidance;
    case "PROXY_ERROR":
    case "UPSTREAM_ERROR":
      return e.proxyErrorGuidance;
    default:
      return null;
  }
}
