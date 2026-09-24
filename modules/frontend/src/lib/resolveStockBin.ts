import type { BarnNode, BinNode, PenNode } from "@/lib/types";

/** Auto-managed storage codes (hidden when hierarchy UI is on). */
export const DEFAULT_PEN_CODE = "_DEFAULT";
export const DEFAULT_BIN_CODE = "_DEFAULT";

/** Prefer default pen/bin, then first active stockable bin under the barn. */
export function resolveBinFromBarn(barn: BarnNode | null | undefined): BinNode | null {
  if (!barn) return null;
  const pens = barn.pens ?? [];

  const defaultPen =
    pens.find((pen) => pen.is_active && pen.code === DEFAULT_PEN_CODE) ??
    pens.find((pen) => pen.is_active);

  if (!defaultPen) return null;

  const preferred =
    defaultPen.bins.find((bin) => bin.is_active && bin.code === DEFAULT_BIN_CODE) ??
    defaultPen.bins.find((bin) => bin.is_active);
  if (preferred) return preferred;

  for (const pen of pens.filter((p) => p.is_active)) {
    const bin = pen.bins.find((b) => b.is_active);
    if (bin) return bin;
  }
  return null;
}

export function isDefaultPen(pen: PenNode | null | undefined): boolean {
  return pen?.code === DEFAULT_PEN_CODE;
}

export function isDefaultBin(bin: BinNode | null | undefined): boolean {
  return bin?.code === DEFAULT_BIN_CODE;
}

/** True when stock is the barn's implicit default pen+bin (show site > barn only). */
export function isImplicitBarnStorage(
  pen: PenNode | null | undefined,
  bin: BinNode | null | undefined,
): boolean {
  return Boolean(pen && bin && isDefaultPen(pen) && isDefaultBin(bin));
}
