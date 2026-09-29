"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem, SiteNode } from "@/lib/types";

const RECEIVABLE_STATUSES = new Set(["CONFIRMED", "PARTIALLY_RECEIVED"]);

type PurchaseOrderLine = {
  line_id: string;
  line_number: number;
  item_id: string;
  qty_ordered: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
  qty_received: string;
  cancelled_at: string | null;
};

type PurchaseOrder = {
  id: string;
  po_number: string;
  status: string;
  destination_site_id: string;
  lines: PurchaseOrderLine[];
};

type OpenLine = { po: PurchaseOrder; line: PurchaseOrderLine; pending: number };

type Props = {
  siteId: string;
  onReceived: () => void;
  onError: (error: { title: string; guidance: string }) => void;
};

function activeBins(site: SiteNode | undefined) {
  return (site?.barns ?? [])
    .filter((barn) => barn.is_active)
    .flatMap((barn) =>
      barn.pens
        .filter((pen) => pen.is_active)
        .flatMap((pen) =>
          pen.bins.filter((bin) => bin.is_active).map((bin) => ({ ...bin, label: `${barn.code} / ${pen.code} / ${bin.code}` })),
        ),
    );
}

async function loadOpenLines(): Promise<OpenLine[]> {
  const list = await apiFetch<{ items: { id: string; status: string }[] }>("procurement/purchase-orders", {
    searchParams: { limit: "200" },
  });
  const receivable = (list.items ?? []).filter((po) => RECEIVABLE_STATUSES.has(po.status));
  const details = await Promise.all(
    receivable.map((po) => apiFetch<PurchaseOrder>(`procurement/purchase-orders/${po.id}`)),
  );
  return details.flatMap((po) =>
    po.lines
      .filter((line) => !line.cancelled_at)
      .map((line) => ({ po, line, pending: Number(line.qty_ordered) - Number(line.qty_received) }))
      .filter((entry) => entry.pending > 0),
  );
}

/** Post a supplier receipt against an open PO line without leaving the tracker. */
export function ReceiveStockPanel({ siteId, onReceived, onError }: Props) {
  const t = useMessages();
  const tt = t.tracking;
  const { sites, selectedBinId } = useSelectedBin();
  const [open, setOpen] = useState(false);
  const [lines, setLines] = useState<OpenLine[] | null>(null);
  const [items, setItems] = useState<Record<string, InventoryItem>>({});
  const [lineId, setLineId] = useState("");
  const [binId, setBinId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function refresh() {
    const [openLines, itemList] = await Promise.all([
      loadOpenLines(),
      apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
    ]);
    setLines(openLines);
    setItems(Object.fromEntries((itemList.items ?? []).map((item) => [item.id, item])));
  }

  useEffect(() => {
    if (!open || lines !== null) return;
    refresh().catch((err) => onError(formatApiError(err)));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once when first opened
  }, [open]);

  const visibleLines = useMemo(
    () => (lines ?? []).filter((entry) => !siteId || entry.po.destination_site_id === siteId),
    [lines, siteId],
  );
  const selected = visibleLines.find((entry) => entry.line.line_id === lineId) ?? visibleLines[0];
  const site = sites.find((s) => s.id === selected?.po.destination_site_id);
  const bins = useMemo(() => activeBins(site), [site]);
  const item = selected ? items[selected.line.item_id] : undefined;

  useEffect(() => {
    if (bins.some((bin) => bin.id === binId)) return;
    setBinId(bins.find((bin) => bin.id === selectedBinId)?.id ?? bins[0]?.id ?? "");
  }, [bins, binId, selectedBinId]);

  function lineLabel(entry: OpenLine): string {
    const lineItem = items[entry.line.item_id];
    const lineSite = sites.find((s) => s.id === entry.po.destination_site_id);
    return tt.receiveLineOption
      .replace("{po}", `${entry.po.po_number} L${entry.line.line_number}`)
      .replace("{item}", lineItem ? `${lineItem.code} — ${lineItem.name}` : entry.line.item_id.slice(0, 8))
      .replace("{pending}", entry.pending.toLocaleString(undefined, { maximumFractionDigits: 3 }))
      .replace("{uom}", entry.line.qty_uom)
      .replace("{site}", lineSite?.code ?? entry.po.destination_site_id.slice(0, 8));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !binId) return;
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    setBusy(true);
    setMessage(null);
    try {
      await apiFetch("procurement/receive-line", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          purchase_order_line_id: selected.line.line_id,
          bin_id: binId,
          quantity: String(form.get("quantity")),
          qty_uom: selected.line.qty_uom,
          unit_cost: String(form.get("unit_cost") || selected.line.unit_cost),
          currency: selected.line.currency,
          lot_code: String(form.get("lot_code")).trim(),
          expiry_date: String(form.get("expiry_date") || "") || null,
        },
      });
      formEl.reset();
      setMessage(tt.receiveDone);
      onReceived();
      await refresh();
    } catch (err) {
      onError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={() => setOpen(true)} className="bg-teal text-surface-raised px-4 py-2 text-sm">
          {tt.receiveOpen}
        </button>
        {message ? <p className="text-sm text-ok">{message}</p> : null}
      </div>
    );
  }

  return (
    <section className="vp-panel space-y-4 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-medium">{tt.receiveTitle}</p>
          <p className="text-ink-muted mt-1 max-w-2xl leading-relaxed">{tt.receiveIntro}</p>
        </div>
        <button type="button" onClick={() => setOpen(false)} className="underline text-ink-muted">
          {tt.receiveClose}
        </button>
      </div>

      {message ? <p className="text-ok">{message}</p> : null}

      {lines === null ? (
        <p className="text-ink-muted">{t.common.loading}</p>
      ) : visibleLines.length === 0 ? (
        <p className="text-ink-muted">
          {tt.receiveNoLines}{" "}
          <Link href="/procurement" className="underline text-teal">
            {tt.receiveCreatePo}
          </Link>
        </p>
      ) : (
        <form key={selected?.line.line_id} onSubmit={submit} className="grid sm:grid-cols-2 gap-4">
          <FormField label={tt.receiveLine} description={tt.receiveLineHelp} className="sm:col-span-2">
            <select
              value={selected?.line.line_id ?? ""}
              onChange={(e) => setLineId(e.target.value)}
              className="w-full border border-line px-2.5 py-2"
            >
              {visibleLines.map((entry) => (
                <option key={entry.line.line_id} value={entry.line.line_id}>
                  {lineLabel(entry)}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label={`${tt.receiveQuantity} (${selected?.line.qty_uom ?? ""})`} description={tt.receiveQuantityHelp}>
            <input
              name="quantity"
              type="number"
              min="0"
              step="any"
              required
              defaultValue={selected ? String(selected.pending) : ""}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={tt.receiveBin} description={tt.receiveBinHelp}>
            {bins.length === 0 ? (
              <p className="border border-line px-2.5 py-2 text-block">{tt.receiveNoBins}</p>
            ) : (
              <select
                value={binId}
                onChange={(e) => setBinId(e.target.value)}
                className="w-full border border-line px-2.5 py-2"
              >
                {bins.map((bin) => (
                  <option key={bin.id} value={bin.id}>
                    {bin.label}
                  </option>
                ))}
              </select>
            )}
          </FormField>
          <FormField label={tt.receiveLot} description={tt.receiveLotHelp}>
            <input name="lot_code" required className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <FormField label={`${tt.receiveUnitCost} (${selected?.line.currency ?? ""})`} description={tt.receiveUnitCostHelp}>
            <input
              name="unit_cost"
              type="number"
              min="0"
              step="any"
              defaultValue={selected?.line.unit_cost ?? ""}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          {item?.item_class === "medical_product" ? (
            <FormField label={tt.receiveExpiry} description={tt.receiveExpiryHelp}>
              <input name="expiry_date" type="date" required className="w-full border border-line px-2.5 py-2" />
            </FormField>
          ) : null}
          <div className="sm:col-span-2 flex flex-wrap items-center gap-4">
            <button
              type="submit"
              disabled={busy || !binId}
              className="bg-teal text-surface-raised px-4 py-2 disabled:opacity-40"
            >
              {tt.receiveSubmit}
            </button>
            <Link href="/transfers" className="underline text-teal">
              {tt.receiveTransfer}
            </Link>
          </div>
        </form>
      )}
    </section>
  );
}
