/** Purchase-order header tones (shared Calm Workshop tokens with receipt history). */

import {
  RECEIPT_STATUS_TONES,
  type ReceiptStatusTone,
} from "./receiptStatusTones";

export const PO_HEADER_STATUSES = [
  "DRAFT",
  "CONFIRMED",
  "PARTIALLY_RECEIVED",
  "FULLY_RECEIVED",
  "CANCELLED",
] as const;

export type PoHeaderStatus = (typeof PO_HEADER_STATUSES)[number];

export type PoStatusToneMap = Record<PoHeaderStatus, ReceiptStatusTone>;

export const DEFAULT_PO_STATUS_TONES: PoStatusToneMap = {
  DRAFT: "warn",
  CONFIRMED: "info",
  PARTIALLY_RECEIVED: "teal",
  FULLY_RECEIVED: "ok",
  CANCELLED: "neutral",
};

export function mergePoStatusTones(
  stored: Partial<Record<string, string>> | null | undefined,
): PoStatusToneMap {
  const next: PoStatusToneMap = { ...DEFAULT_PO_STATUS_TONES };
  if (!stored) return next;
  for (const status of PO_HEADER_STATUSES) {
    const tone = stored[status];
    if (tone && (RECEIPT_STATUS_TONES as readonly string[]).includes(tone)) {
      next[status] = tone as ReceiptStatusTone;
    }
  }
  return next;
}
