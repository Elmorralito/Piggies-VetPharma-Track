/** Calm Workshop tones for stored-receipts history rows (admin-configurable). */

export const RECEIPT_IMPORT_STATES = [
  "uploaded",
  "extracting",
  "needs_review",
  "pending_approval",
  "approved_for_apply",
  "finalized",
  "failed",
  "cancelled",
  "cancelled_by_approver",
] as const;

export type ReceiptImportState = (typeof RECEIPT_IMPORT_STATES)[number];

export const RECEIPT_STATUS_TONES = [
  "neutral",
  "info",
  "warn",
  "ok",
  "danger",
  "teal",
] as const;

export type ReceiptStatusTone = (typeof RECEIPT_STATUS_TONES)[number];

export type ReceiptStatusToneMap = Record<ReceiptImportState, ReceiptStatusTone>;

/** Defaults: review / approval / failure stand out for PO revision scanning. */
export const DEFAULT_RECEIPT_STATUS_ROW_TONES: ReceiptStatusToneMap = {
  uploaded: "neutral",
  extracting: "info",
  needs_review: "warn",
  pending_approval: "teal",
  approved_for_apply: "ok",
  finalized: "ok",
  failed: "danger",
  cancelled: "neutral",
  cancelled_by_approver: "neutral",
};

export function mergeReceiptStatusRowTones(
  stored: Partial<Record<string, string>> | null | undefined,
): ReceiptStatusToneMap {
  const next: ReceiptStatusToneMap = { ...DEFAULT_RECEIPT_STATUS_ROW_TONES };
  if (!stored) return next;
  for (const state of RECEIPT_IMPORT_STATES) {
    const tone = stored[state];
    if (tone && (RECEIPT_STATUS_TONES as readonly string[]).includes(tone)) {
      next[state] = tone as ReceiptStatusTone;
    }
  }
  return next;
}

export function receiptRowToneClass(tone: ReceiptStatusTone, open: boolean): string {
  const openClass = open ? " vp-receipt-row--open" : "";
  return `vp-receipt-row vp-receipt-row--${tone}${openClass}`;
}
