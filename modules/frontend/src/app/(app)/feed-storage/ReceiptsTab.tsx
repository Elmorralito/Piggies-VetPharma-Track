"use client";


import { Select } from "@/components/Select";
import { idempotentMutation } from "@papita/web-data";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { FeedWeightPreview } from "@/components/FeedWeightPreview";
import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import {
  allowedInboundUnitsForBin,
  barnsForStage,
  effectiveBarnMode,
  isBinAllowedForMode,
  type UnitOption,
} from "@/lib/feedStorage";
import type { BarnNode, BinNode, InventoryItem, SiteNode } from "@/lib/types";

type Supplier = { id: string; code: string; name: string };
type PoLine = {
  line_id: string;
  line_number: number;
  item_id: string;
  qty_ordered: string;
  qty_received: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
};
type PurchaseOrder = {
  id: string;
  po_number: string;
  status: string;
  destination_site_id: string;
  lines: PoLine[];
};
type ReceiveDraft = { qty: string; uom: string; binId: string; lotCode: string };
type ReceiptReviewLine = { matched_item_id: string | null; production_stage?: string | null };
type ReceiptImport = {
  id: string;
  supplier_id: string;
  destination_site_id: string;
  destination_barn_id: string;
  destination_bin_id?: string | null;
  intake_context?: string;
  state: string;
  uploaded_at: string;
  document?: { original_filename: string } | null;
};

type Props = {
  siteTree: SiteNode | null;
  barnId: string;
  units: UnitOption[];
  itemsById: Map<string, InventoryItem>;
  onReload: () => Promise<void>;
  onError: (err: { title: string; guidance: string }) => void;
  onSuccess: (msg: string) => void;
};

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      const comma = result.indexOf(",");
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(new Error("Could not read file"));
    reader.readAsDataURL(file);
  });
}

export function ReceiptsTab({
  siteTree,
  barnId,
  units,
  itemsById,
  onReload,
  onError,
  onSuccess,
}: Props) {
  const t = useMessages();
  const fs = t.feedStorage;

  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [imports, setImports] = useState<ReceiptImport[]>([]);
  const [supplierId, setSupplierId] = useState("");
  const [uploadBarnId, setUploadBarnId] = useState("");
  const [uploadBinId, setUploadBinId] = useState("");
  const [selectedFileName, setSelectedFileName] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [receiveDrafts, setReceiveDrafts] = useState<
    Record<string, ReceiveDraft>
  >({});
  // Feed stage the receipt gave each item, by purchase order then item. Routes the default bin to the right barn.
  const [stageByOrder, setStageByOrder] = useState<Record<string, Record<string, string>>>({});
  // Orders whose receipt was already read. A stage does not change once the order is confirmed.
  const stagesRead = useRef(new Set<string>());

  const loadStages = useCallback(async (feedOrders: PurchaseOrder[]) => {
    const found: Record<string, Record<string, string>> = {};
    const unread = feedOrders.filter((po) => !stagesRead.current.has(po.id));
    await Promise.all(
      unread.map(async (po) => {
        try {
          const review = await apiFetch<{ lines: ReceiptReviewLine[] }>(
            `procurement/purchase-orders/${po.id}/receipt-review`,
          );
          const stages: Record<string, string> = {};
          for (const row of review.lines ?? []) {
            if (row.matched_item_id && row.production_stage) stages[row.matched_item_id] = row.production_stage;
          }
          stagesRead.current.add(po.id);
          if (Object.keys(stages).length > 0) found[po.id] = stages;
        } catch {
          // A missing receipt review only means no stage hint. Receiving still works with the first bin.
          // The order is not marked as read, so the next load tries again.
        }
      }),
    );
    if (Object.keys(found).length > 0) setStageByOrder((prev) => ({ ...prev, ...found }));
  }, []);

  const loadData = useCallback(async () => {
    if (!siteTree) return;
    try {
      const [supRes, poRes, impRes] = await Promise.all([
        apiFetch<{ items: Supplier[] }>("procurement/suppliers", { searchParams: { limit: "100" } }).catch(() => ({
          items: [],
        })),
        apiFetch<{ items: PurchaseOrder[] }>("procurement/purchase-orders", {
          searchParams: { limit: "50", site_id: siteTree.id },
        }).catch(() => ({ items: [] })),
        apiFetch<{ items: ReceiptImport[] }>("procurement/receipt-imports", {
          searchParams: { limit: "30" },
        }).catch(() => ({ items: [] })),
      ]);
      setSuppliers(supRes.items ?? []);
      const firstSupId = supRes.items?.[0]?.id;
      if (firstSupId) {
        setSupplierId((prev) => prev || firstSupId);
      }
      const feedOrders = (poRes.items ?? []).filter(
        (po) =>
          (po.status === "confirmed" || po.status === "partially_received") &&
          (po.lines ?? []).some((ln) => itemsById.get(ln.item_id)?.item_class === "feed_ingredient"),
      );
      setOrders(feedOrders);
      void loadStages(feedOrders);
      setImports(
        (impRes.items ?? []).filter(
          (imp) => imp.destination_site_id === siteTree.id && imp.intake_context === "feed_mill",
        ),
      );
    } catch (err) {
      onError(formatApiError(err));
    }
  }, [itemsById, loadStages, onError, siteTree]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const activeBarns = useMemo(
    () => (siteTree?.barns ?? []).filter((b) => b.is_active && (!barnId || b.id === barnId)),
    [barnId, siteTree],
  );

  useEffect(() => {
    if (activeBarns.length > 0 && !activeBarns.some((b) => b.id === uploadBarnId)) {
      setUploadBarnId(activeBarns[0].id);
    }
  }, [activeBarns, uploadBarnId]);

  const eligibleBins = useMemo(() => {
    if (!siteTree) return [] as Array<{ bin: BinNode; barn: BarnNode }>;
    const out: Array<{ bin: BinNode; barn: BarnNode }> = [];
    for (const barn of siteTree.barns) {
      if (!barn.is_active) continue;
      if (barnId && barn.id !== barnId) continue;
      const mode = effectiveBarnMode(barn, siteTree);
      for (const pen of barn.pens) {
        if (!pen.is_active) continue;
        for (const bin of pen.bins) {
          if (!bin.is_active) continue;
          if (isBinAllowedForMode(bin.storage_kind, mode)) {
            out.push({ bin, barn });
          }
        }
      }
    }
    return out;
  }, [barnId, siteTree]);

  /** The first bin in a barn that runs the stage, else the first bin. */
  function defaultBinFor(stage: string | null | undefined): string {
    const stageBarns = barnsForStage(stage, siteTree?.barns ?? []);
    const inStageBarn = eligibleBins.find(({ barn }) => stageBarns.includes(barn.id));
    return (inStageBarn ?? eligibleBins[0])?.bin.id ?? "";
  }

  /** What to tell the user about the bin they have selected for a row that names a feed stage. */
  function stageHint(stage: string, binId: string): string {
    const stageBarns = barnsForStage(stage, siteTree?.barns ?? []);
    const selectedBarn = eligibleBins.find((entry) => entry.bin.id === binId)?.barn.id;
    const text =
      stageBarns.length === 0
        ? fs.receiptsStageNoBarnHint
        : selectedBarn !== undefined && stageBarns.includes(selectedBarn)
          ? fs.receiptsStageBarnHint
          : fs.receiptsStageOtherBarnHint;
    return text.replace("{stage}", stage);
  }

  const uploadMutation = useMutation({
    mutationFn: idempotentMutation<
      { siteId: string; supplierId: string; uploadBarnId: string; uploadBinId: string; file: File },
      unknown
    >(async ({ siteId, supplierId: supId, uploadBarnId: bId, uploadBinId: binIdVal, file }, idempotencyKey) => {
      const created = await apiFetch<ReceiptImport>("procurement/receipt-imports", {
        method: "POST",
        idempotencyKey: `${idempotencyKey}:create`,
        body: {
          supplier_id: supId,
          destination_site_id: siteId,
          destination_barn_id: bId,
          intake_context: "feed_mill",
          ...(binIdVal ? { destination_bin_id: binIdVal } : {}),
        },
      });
      const content_base64 = await fileToBase64(file);
      return apiFetch(`procurement/receipt-imports/${created.id}/document`, {
        method: "PUT",
        idempotencyKey: `${idempotencyKey}:doc`,
        body: { filename: file.name, content_base64 },
      });
    }),
    onSuccess: () => {
      if (fileRef.current) fileRef.current.value = "";
      setSelectedFileName(null);
      onSuccess(fs.receiptsOpenIntake);
      void loadData();
    },
    onError: (err) => onError(formatApiError(err)),
  });

  const receiveLineMutation = useMutation({
    mutationFn: idempotentMutation<
      { lineId: string; qty: string; uom: string; body: Record<string, unknown> },
      unknown
    >(({ body }, idempotencyKey) =>
      apiFetch("procurement/receive-line", { method: "POST", idempotencyKey, body }),
    ),
    onSuccess: (_, { qty, uom }) => {
      onSuccess(fs.receiptsReceiveSuccess.replace("{qty}", qty).replace("{uom}", uom));
      void Promise.all([loadData(), onReload()]);
    },
    onError: (err) => onError(formatApiError(err)),
  });

  const uploading = uploadMutation.isPending;
  const receivingLineId = receiveLineMutation.isPending ? receiveLineMutation.variables.lineId : null;

  function onUploadReceipt(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!siteTree || !supplierId || !uploadBarnId || !file) return;
    uploadMutation.mutate({ siteId: siteTree.id, supplierId, uploadBarnId, uploadBinId, file });
  }

  /** ``draft`` is what the row shows, including the defaults the user did not change. */
  function receiveLine(line: PoLine, draft: ReceiveDraft) {
    const binId = draft.binId || eligibleBins[0]?.bin.id || "";
    const qty = draft.qty;
    const uom = draft.uom || line.qty_uom;
    if (!binId || !qty || !uom) return;
    receiveLineMutation.mutate({
      lineId: line.line_id,
      qty,
      uom,
      body: {
        purchase_order_line_id: line.line_id,
        bin_id: binId,
        quantity: qty,
        qty_uom: uom,
        unit_cost: line.unit_cost,
        currency: line.currency,
        ...(draft.lotCode.trim() ? { lot_code: draft.lotCode.trim() } : {}),
      },
    });
  }

  return (
    <div className="space-y-6">
      <form
        onSubmit={(e) => void onUploadReceipt(e)}
        className="grid w-full min-w-0 gap-x-4 gap-y-5 vp-panel sm:grid-cols-2 lg:grid-cols-3"
      >
        <header className="space-y-1 sm:col-span-2 lg:col-span-3">
          <h3 className="text-base font-semibold tracking-tight">{fs.receiptsUploadHeading}</h3>
          <p className="text-xs text-ink-muted leading-relaxed text-pretty">{fs.receiptsUploadHelp}</p>
        </header>
        <FormField label={fs.receiptsSupplier} description={fs.receiptsSupplierHelp}>
          <Select
            required
            value={supplierId}
            onChange={(e) => setSupplierId(e.target.value)}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="">{t.common.select}</option>
            {suppliers.map((s) => (
              <option key={s.id} value={s.id}>
                {s.code} — {s.name}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={fs.barnFilter} description={fs.receiptsBarnHelp}>
          <Select
            required
            value={uploadBarnId}
            onChange={(e) => setUploadBarnId(e.target.value)}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            {activeBarns.map((b) => (
              <option key={b.id} value={b.id}>
                {b.code} — {b.name}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={fs.receiptsDestBin} description={fs.receiptsDestBinHelp}>
          <Select
            value={uploadBinId}
            onChange={(e) => setUploadBinId(e.target.value)}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="">{fs.receiptsAutoBin}</option>
            {eligibleBins
              .filter((row) => !uploadBarnId || row.barn.id === uploadBarnId)
              .map(({ bin }) => (
                <option key={bin.id} value={bin.id}>
                  {bin.code} — {bin.name} ({bin.storage_kind ?? "general"})
                </option>
              ))}
          </Select>
        </FormField>
        <div className="sm:col-span-2 lg:col-span-3">
          <FormField label={fs.receiptsPdfFile} description={fs.receiptsPdfHelp}>
            <input
              ref={fileRef}
              required
              type="file"
              accept="application/pdf,.pdf"
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm file:mr-3 file:border-0 file:bg-teal-soft file:px-2.5 file:py-1 file:text-teal-deep"
              onChange={(e) => setSelectedFileName(e.target.files?.[0]?.name ?? null)}
            />
          </FormField>
        </div>
        <div className="flex items-center gap-3 border-t border-line/70 pt-4 sm:col-span-2 lg:col-span-3">
          <button
            type="submit"
            disabled={uploading || !supplierId || !uploadBarnId}
            className="vp-btn-primary min-h-11 px-5 py-2 text-sm font-medium disabled:opacity-40"
          >
            {uploading ? t.common.saving : fs.receiptsUploadOpen}
          </button>
          {selectedFileName ? (
            <span className="min-w-0 truncate text-xs text-ink-muted">{selectedFileName}</span>
          ) : null}
        </div>
      </form>

      <section className="vp-panel space-y-3">
        <h3 className="text-base font-semibold tracking-tight">{fs.receiptsConfirmedHeading}</h3>
        {orders.length === 0 ? (
          <p className="text-sm text-ink-muted">{fs.receiptsNoConfirmed}</p>
        ) : (
          <div className="space-y-4">
            {orders.map((po) => (
              <div key={po.id} className="border border-line/70 rounded-sm p-3 space-y-3">
                <p className="font-semibold text-sm code">{po.po_number}</p>
                <div className="space-y-3">
                  {po.lines
                    .filter((ln) => itemsById.get(ln.item_id)?.item_class === "feed_ingredient")
                    .map((ln) => {
                      const item = itemsById.get(ln.item_id);
                      const stage = stageByOrder[po.id]?.[ln.item_id] ?? null;
                      const draft = receiveDrafts[ln.line_id] ?? {
                        qty: String(Math.max(0, Number(ln.qty_ordered) - Number(ln.qty_received)) || ""),
                        uom: ln.qty_uom,
                        binId: defaultBinFor(stage),
                        lotCode: "",
                      };
                      const binObj = eligibleBins.find((e) => e.bin.id === draft.binId)?.bin ?? null;
                      const allowedUnits = allowedInboundUnitsForBin(binObj, units, item);
                      const effectiveUom = allowedUnits.some((u) => u.code === draft.uom)
                        ? draft.uom
                        : (allowedUnits[0]?.code ?? ln.qty_uom);

                      return (
                        <div
                          key={ln.line_id}
                          className="grid gap-2 sm:grid-cols-2 lg:grid-cols-6 items-end border-t border-line/50 pt-2.5 text-sm"
                        >
                          <div>
                            <p className="font-medium text-ink">{item?.name ?? ln.item_id.slice(0, 8)}</p>
                            <p className="text-xs text-ink-muted tabular-nums">
                              {fs.receiptsOrdered}: {ln.qty_ordered} {ln.qty_uom} · {fs.receiptsReceived}:{" "}
                              {ln.qty_received}
                              {item?.sack_weight ? ` · ${item.sack_weight} ${item.base_uom}/sack` : ""}
                            </p>
                          </div>
                          <FormField label={fs.receiptsReceiveBin}>
                            <Select
                              value={draft.binId}
                              onChange={(e) =>
                                setReceiveDrafts((prev) => ({
                                  ...prev,
                                  [ln.line_id]: { ...draft, binId: e.target.value },
                                }))
                              }
                              className="vp-input w-full min-h-9 px-2 py-1 text-xs"
                            >
                              {eligibleBins.map(({ bin, barn }) => (
                                <option key={bin.id} value={bin.id}>
                                  {barn.code}/{bin.code} ({bin.storage_kind ?? "general"})
                                </option>
                              ))}
                            </Select>
                            {stage ? <p className="mt-1 text-xs text-ink-muted">{stageHint(stage, draft.binId)}</p> : null}
                          </FormField>
                          <FormField label={fs.receiptsReceiveQty}>
                            <input
                              type="number"
                              step="any"
                              min="0.000001"
                              value={draft.qty}
                              onChange={(e) =>
                                setReceiveDrafts((prev) => ({
                                  ...prev,
                                  [ln.line_id]: { ...draft, qty: e.target.value },
                                }))
                              }
                              className="vp-input w-full min-h-9 px-2 py-1 text-xs tabular-nums"
                            />
                          </FormField>
                          <FormField label={fs.receiptsReceiveUom}>
                            <Select
                              value={effectiveUom}
                              onChange={(e) =>
                                setReceiveDrafts((prev) => ({
                                  ...prev,
                                  [ln.line_id]: { ...draft, uom: e.target.value },
                                }))
                              }
                              className="vp-input w-full min-h-9 px-2 py-1 text-xs"
                            >
                              {allowedUnits.map((u) => (
                                <option key={u.code} value={u.code}>
                                  {u.code}
                                </option>
                              ))}
                            </Select>
                          </FormField>
                          <FormField label={fs.receiptsLotCode}>
                            <input
                              value={draft.lotCode}
                              onChange={(e) =>
                                setReceiveDrafts((prev) => ({
                                  ...prev,
                                  [ln.line_id]: { ...draft, lotCode: e.target.value },
                                }))
                              }
                              className="vp-input w-full min-h-9 px-2 py-1 text-xs code"
                            />
                          </FormField>
                          <div className="space-y-1">
                            <button
                              type="button"
                              disabled={receivingLineId === ln.line_id || eligibleBins.length === 0}
                              onClick={() => void receiveLine({ ...ln, qty_uom: effectiveUom }, { ...draft, uom: effectiveUom })}
                              className="w-full vp-btn-primary px-3 py-2 text-xs font-medium rounded-sm disabled:opacity-50"
                            >
                              {receivingLineId === ln.line_id ? t.common.saving : fs.receiptsReceiveSubmit}
                            </button>
                            <FeedWeightPreview
                              compact
                              quantity={draft.qty}
                              enteredUom={effectiveUom}
                              item={item}
                            />
                          </div>
                        </div>
                      );
                    })}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="vp-panel space-y-2">
        <h3 className="text-base font-semibold tracking-tight">{fs.receiptsRecentHeading}</h3>
        {imports.length === 0 ? (
          <p className="text-sm text-ink-muted">{fs.receiptsNoImports}</p>
        ) : (
          <ul className="divide-y divide-line/60 text-sm">
            {imports.map((imp) => (
              <li key={imp.id} className="py-2 flex items-center justify-between gap-3">
                <div>
                  <p className="font-medium text-ink">
                    {imp.document?.original_filename ?? imp.id.slice(0, 8)}
                  </p>
                  <p className="text-xs text-ink-muted code">{imp.state}</p>
                </div>
                <Link
                  href={`/procurement/receipt-intake?import_id=${imp.id}`}
                  className="text-xs underline text-teal hover:text-teal-deep"
                >
                  {fs.receiptsOpenIntake}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
