/** Calm Workshop tones for correction-audit field chips (admin-configurable). */

import {
  RECEIPT_STATUS_TONES,
  type ReceiptStatusTone,
} from "./receiptStatusTones";

export const CORRECTION_AUDIT_FIELDS = [
  "cancelled_at",
  "lines_cancelled",
  "lines_restored",
  "unit_cost",
  "currency",
  "qty_uom",
  "qty_ordered",
  "item_id",
  "cancel_line",
  "destination_site_id",
  "supplier_id",
  "invoice_date",
  "supplier_invoice_ref",
  "receipt_import_synced",
  "quantity",
  "destination_bin_id",
  "initiated_at",
  "completed_at",
] as const;

export type CorrectionAuditField = (typeof CORRECTION_AUDIT_FIELDS)[number];

export type CorrectionAuditFieldToneMap = Record<CorrectionAuditField, ReceiptStatusTone>;

export const DEFAULT_CORRECTION_AUDIT_FIELD_TONES: CorrectionAuditFieldToneMap = {
  cancelled_at: "danger",
  lines_cancelled: "warn",
  lines_restored: "ok",
  unit_cost: "info",
  currency: "info",
  qty_uom: "teal",
  qty_ordered: "teal",
  item_id: "teal",
  cancel_line: "danger",
  destination_site_id: "info",
  supplier_id: "info",
  invoice_date: "neutral",
  supplier_invoice_ref: "neutral",
  receipt_import_synced: "teal",
  quantity: "teal",
  destination_bin_id: "info",
  initiated_at: "neutral",
  completed_at: "ok",
};

export function mergeCorrectionAuditFieldTones(
  stored: Partial<Record<string, string>> | null | undefined,
): CorrectionAuditFieldToneMap {
  const next: CorrectionAuditFieldToneMap = { ...DEFAULT_CORRECTION_AUDIT_FIELD_TONES };
  if (!stored) return next;
  for (const field of CORRECTION_AUDIT_FIELDS) {
    const tone = stored[field];
    if (tone && (RECEIPT_STATUS_TONES as readonly string[]).includes(tone)) {
      next[field] = tone as ReceiptStatusTone;
    }
  }
  return next;
}

export function correctionAuditFieldTone(
  field: string,
  tones: CorrectionAuditFieldToneMap,
): ReceiptStatusTone {
  if ((CORRECTION_AUDIT_FIELDS as readonly string[]).includes(field)) {
    return tones[field as CorrectionAuditField];
  }
  return "neutral";
}
