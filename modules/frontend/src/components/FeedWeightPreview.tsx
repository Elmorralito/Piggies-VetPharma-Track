"use client";

import { useMemo } from "react";

import { useMessages } from "@/i18n/LocaleProvider";
import { previewBaseWeight } from "@/lib/feedStorage";
import type { InventoryItem } from "@/lib/types";

type Props = {
  quantity: string;
  enteredUom: string;
  item: Pick<InventoryItem, "item_class" | "base_uom" | "sack_weight" | "bulk_density"> | null | undefined;
  compact?: boolean;
};

/** Live weight-conversion preview matching server `domain/feed_mill/weight.py` rules. */
export function FeedWeightPreview({ quantity, enteredUom, item, compact = false }: Props) {
  const { feedStorage: fs } = useMessages();

  const preview = useMemo(() => {
    if (!item || item.item_class !== "feed_ingredient" || !quantity || !enteredUom) {
      return null;
    }
    return previewBaseWeight({
      quantity,
      enteredUom,
      baseUom: item.base_uom,
      sackWeight: item.sack_weight,
      bulkDensity: item.bulk_density,
    });
  }, [enteredUom, item, quantity]);

  if (!preview) return null;
  if (!preview.ok && preview.reason === "invalid_quantity") return null;

  if (compact) {
    return preview.ok ? (
      <p className="text-[11px] text-teal-deep tabular-nums">
        ≈ {preview.weight} {preview.baseUom}
      </p>
    ) : null;
  }

  return (
    <p className={`text-xs ${preview.ok ? "text-teal-deep font-medium" : "text-block"}`}>
      {preview.ok
        ? fs.previewWillPost
            .replace("{weight}", preview.weight)
            .replace("{baseUom}", preview.baseUom)
            .replace("{factor}", preview.factor)
        : preview.reason === "missing_sack_weight"
          ? fs.previewMissingSackWeight
          : preview.reason === "missing_bulk_density"
            ? fs.previewMissingBulkDensity
            : fs.previewNotConvertible}
    </p>
  );
}
