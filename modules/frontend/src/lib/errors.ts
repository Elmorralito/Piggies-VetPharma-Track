export type ApiErrorBody = {
  error: {
    error_code: string;
    message: string;
    details?: Record<string, unknown>;
  };
};

export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, body: ApiErrorBody) {
    super(body.error.message);
    this.name = "ApiClientError";
    this.status = status;
    this.errorCode = body.error.error_code;
    this.details = body.error.details ?? {};
  }
}

/** Map backend error_code to operator-facing guidance. */
export function guidanceForError(errorCode: string): string {
  switch (errorCode) {
    case "VFD_AUTHORIZATION_REQUIRED":
    case "VFD_NOT_APPLICABLE":
      return "Select an applicable VFD on Compliance before consuming this medical product. VFDs are never auto-picked.";
    case "DOSE_LIMIT_EXCEEDED":
      return "This consumption would exceed the VFD dose limit. Reduce quantity or amend the VFD.";
    case "STALE_VERSION":
      return "Someone else decided this request. Reload the latest version, then approve or reject again.";
    case "IDEMPOTENCY_KEY_CONFLICT":
      return "This Idempotency-Key was already used with a different payload. Start a new submit.";
    case "INSUFFICIENT_STOCK":
      return "On-hand stock is insufficient for FEFO allocation at this bin.";
    case "LEDGER_TRANSACTION_NOT_FOUND":
      return "No ledger row matches that transaction id in your tenant. Paste the original input_transaction UUID.";
    case "LEDGER_ALREADY_CORRECTED":
      return "That ledger row already has a linked correction. Corrections are one-shot per original.";
    case "CORRECTION_QUANTITY_MISMATCH":
    case "LINKED_CORRECTION_REQUIRED":
      return "The correction must fully reverse the original quantity and stay linked to it.";
    case "AUTHORIZATION_DENIED":
    case "FORBIDDEN":
      return "Your site role grant does not allow this action. Ask an inventory manager to assign the right grant.";
    case "VALIDATION_ERROR":
      return "Check the highlighted fields and try again.";
    default:
      return "Review the message above and retry, or open the related workbench screen.";
  }
}
