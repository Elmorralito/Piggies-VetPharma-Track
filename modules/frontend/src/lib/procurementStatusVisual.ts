import type { ReceiptStatusTone } from "./receiptStatusTones";
import { receiptRowToneClass } from "./receiptStatusTones";

export const PROCUREMENT_STATUS_HIGHLIGHT_MODES = ["chip", "row", "none"] as const;

export type ProcurementStatusHighlightMode = (typeof PROCUREMENT_STATUS_HIGHLIGHT_MODES)[number];

export const DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE: ProcurementStatusHighlightMode = "chip";

export function normalizeProcurementStatusHighlightMode(
  value: string | null | undefined,
): ProcurementStatusHighlightMode {
  if (!value) return DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE;
  const mode = value.trim().toLowerCase();
  if ((PROCUREMENT_STATUS_HIGHLIGHT_MODES as readonly string[]).includes(mode)) {
    return mode as ProcurementStatusHighlightMode;
  }
  return DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE;
}

/** Tone applied to the status chip for the current highlight mode. */
export function statusChipTone(
  semanticTone: ReceiptStatusTone,
  mode: ProcurementStatusHighlightMode,
): ReceiptStatusTone | null {
  if (mode !== "chip") return null;
  return semanticTone;
}

/** Row background class for procurement tables (PO list + stored receipts). */
export function statusTableRowClass(
  semanticTone: ReceiptStatusTone,
  mode: ProcurementStatusHighlightMode,
  open = false,
): string {
  if (mode !== "row") return "";
  return receiptRowToneClass(semanticTone, open);
}
