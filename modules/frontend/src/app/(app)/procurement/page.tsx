"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

type Supplier = { id: string; code: string; name: string };

type PurchaseOrderLine = {
  line_id: string;
  line_number: number;
  item_id: string;
  qty_ordered: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
  qty_received: string;
  line_status: string;
  cancelled_at: string | null;
};

type PurchaseOrderSummary = {
  id: string;
  po_number: string;
  status: string;
  supplier_id: string;
  destination_site_id: string;
};

type PurchaseOrderDetail = PurchaseOrderSummary & {
  confirmed_at: string | null;
  lines: PurchaseOrderLine[];
};

export default function ProcurementPage() {
  const { selectedBinId, sites } = useSelectedBin();
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [orders, setOrders] = useState<PurchaseOrderDetail[]>([]);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const itemById = useMemo(() => {
    const map: Record<string, InventoryItem> = {};
    for (const item of items) map[item.id] = item;
    return map;
  }, [items]);

  const receivableLines = useMemo(() => {
    return orders.flatMap((po) =>
      (po.lines ?? [])
        .filter((line) => !line.cancelled_at && po.status === "CONFIRMED")
        .map((line) => ({
          po,
          line,
          label: `${po.po_number} L${line.line_number} · ${itemById[line.item_id]?.code ?? line.item_id.slice(0, 8)}`,
        })),
    );
  }, [orders, itemById]);

  async function reload() {
    try {
      const [s, p, i] = await Promise.all([
        apiFetch<{ items: Supplier[] }>("procurement/suppliers", { searchParams: { limit: "100" } }),
        apiFetch<{ items: PurchaseOrderSummary[] }>("procurement/purchase-orders", {
          searchParams: { limit: "50" },
        }),
        apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
      ]);
      const summaries = p.items ?? [];
      const details = await Promise.all(
        summaries.map((po) =>
          apiFetch<PurchaseOrderDetail>(`procurement/purchase-orders/${po.id}`),
        ),
      );
      setSuppliers(s.items ?? []);
      setOrders(details);
      setItems(i.items ?? []);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  async function createSupplier(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("procurement/suppliers", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { code: String(form.get("code")), name: String(form.get("name")) },
      });
      event.currentTarget.reset();
      setMessage("Supplier created.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function createPo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("procurement/purchase-orders", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          supplier_id: String(form.get("supplier_id")),
          destination_site_id: String(form.get("destination_site_id")),
          po_number: String(form.get("po_number")),
          lines: [
            {
              item_id: String(form.get("item_id")),
              line_number: 1,
              qty_ordered: String(form.get("qty_ordered")),
              qty_uom: String(form.get("qty_uom")),
              unit_cost: String(form.get("unit_cost")),
              currency: String(form.get("currency") || "USD"),
            },
          ],
        },
      });
      event.currentTarget.reset();
      setMessage("Purchase order created.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function confirmPo(poId: string) {
    try {
      await apiFetch(`procurement/purchase-orders/${poId}/confirm`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { confirmed_at: new Date().toISOString() },
      });
      setMessage("PO confirmed.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function cancelLine(poId: string, lineId: string) {
    try {
      await apiFetch(`procurement/purchase-orders/${poId}/lines/${lineId}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { cancelled_at: new Date().toISOString() },
      });
      setMessage("PO line cancelled.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function receiveLine(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBinId) {
      setError({
        title: "Bin required",
        guidance: "Select a destination bin in the spine before receiving.",
      });
      return;
    }
    const form = new FormData(event.currentTarget);
    const lineId = String(form.get("purchase_order_line_id"));
    const selected = receivableLines.find((entry) => entry.line.line_id === lineId);
    const item = selected ? itemById[selected.line.item_id] : undefined;
    try {
      await apiFetch("procurement/receive-line", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          purchase_order_line_id: lineId,
          bin_id: selectedBinId,
          quantity: String(form.get("quantity")),
          qty_uom: String(form.get("qty_uom") || selected?.line.qty_uom || ""),
          unit_cost: String(form.get("unit_cost") || selected?.line.unit_cost || ""),
          currency: String(form.get("currency") || selected?.line.currency || "USD"),
          lot_code: String(form.get("lot_code")),
          received_at: new Date().toISOString(),
          expiry_date: String(form.get("expiry_date") || "") || null,
        },
      });
      if (item?.item_class === "medical_product" && !form.get("expiry_date")) {
        setMessage("Received — medical lots should include expiry.");
      } else {
        setMessage("Line received into selected bin.");
      }
      event.currentTarget.reset();
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-8 max-w-4xl">
      <header>
        <h2 className="text-3xl font-semibold">Procurement</h2>
        <p className="text-ink-muted mt-1">
          Create suppliers and POs, confirm, then receive lines into lots. Header status is derived.
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <form onSubmit={createSupplier} className="grid sm:grid-cols-3 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-3 font-medium">Create supplier</p>
        <input name="code" required placeholder="Code" className="border border-line px-2 py-2" />
        <input name="name" required placeholder="Name" className="border border-line px-2 py-2" />
        <button type="submit" className="bg-teal text-surface-raised">Create</button>
      </form>

      <form onSubmit={createPo} className="grid sm:grid-cols-2 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-2 font-medium">Create purchase order</p>
        <select name="supplier_id" required className="border border-line px-2 py-2">
          <option value="">Supplier</option>
          {suppliers.map((s) => (
            <option key={s.id} value={s.id}>{s.code} — {s.name}</option>
          ))}
        </select>
        <select name="destination_site_id" required className="border border-line px-2 py-2">
          <option value="">Destination site</option>
          {sites.map((s) => (
            <option key={s.id} value={s.id}>{s.code} — {s.name}</option>
          ))}
        </select>
        <input name="po_number" required placeholder="PO number" className="border border-line px-2 py-2" />
        <select name="item_id" required className="border border-line px-2 py-2">
          <option value="">Item</option>
          {items.map((i) => (
            <option key={i.id} value={i.id}>{i.code} — {i.name}</option>
          ))}
        </select>
        <input name="qty_ordered" required placeholder="Qty ordered" className="border border-line px-2 py-2" />
        <input name="qty_uom" required placeholder="UoM" className="border border-line px-2 py-2" />
        <input name="unit_cost" required placeholder="Unit cost" className="border border-line px-2 py-2" />
        <input name="currency" defaultValue="USD" className="border border-line px-2 py-2" />
        <button type="submit" className="sm:col-span-2 bg-teal text-surface-raised py-2">Create PO</button>
      </form>

      <div className="border border-line bg-surface-raised">
        <p className="px-4 py-3 font-medium border-b border-line">Purchase orders</p>
        <ul className="divide-y divide-line">
          {orders.map((po) => (
            <li key={po.id} className="px-4 py-3 text-sm space-y-2">
              <div className="flex flex-wrap gap-3 items-center justify-between">
                <div>
                  <p className="font-medium code">{po.po_number}</p>
                  <p className="text-ink-muted">
                    {po.status} · {po.lines.length} lines
                  </p>
                </div>
                {po.status === "DRAFT" ? (
                  <button type="button" onClick={() => void confirmPo(po.id)} className="underline text-teal">
                    Confirm
                  </button>
                ) : null}
              </div>
              <ul className="ml-2 space-y-1 border-l border-line pl-3">
                {po.lines.map((line) => (
                  <li key={line.line_id} className="flex flex-wrap gap-2 justify-between">
                    <span className="code text-xs">
                      L{line.line_number} · {itemById[line.item_id]?.code ?? line.item_id.slice(0, 8)} ·{" "}
                      {line.qty_received}/{line.qty_ordered} {line.qty_uom}
                      {line.cancelled_at ? " · cancelled" : ` · ${line.line_status}`}
                    </span>
                    {!line.cancelled_at && po.status === "DRAFT" ? (
                      <button
                        type="button"
                        className="underline text-block"
                        onClick={() => void cancelLine(po.id, line.line_id)}
                      >
                        Cancel line
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </div>

      <form onSubmit={receiveLine} className="grid sm:grid-cols-2 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-2 font-medium">Receive PO line into selected bin</p>
        <select name="purchase_order_line_id" required className="sm:col-span-2 border border-line px-2 py-2">
          <option value="">Confirmed PO line</option>
          {receivableLines.map(({ line, label }) => (
            <option key={line.line_id} value={line.line_id}>
              {label}
            </option>
          ))}
        </select>
        <input name="quantity" required placeholder="Quantity" className="border border-line px-2 py-2" />
        <input name="qty_uom" placeholder="UoM (defaults from line)" className="border border-line px-2 py-2" />
        <input name="unit_cost" placeholder="Unit cost (defaults from line)" className="border border-line px-2 py-2" />
        <input name="currency" defaultValue="USD" className="border border-line px-2 py-2" />
        <input name="lot_code" required placeholder="Lot code" className="border border-line px-2 py-2 code" />
        <input name="expiry_date" type="date" className="border border-line px-2 py-2" />
        <button type="submit" className="sm:col-span-2 bg-teal text-surface-raised py-2">
          Receive lot
        </button>
      </form>
    </div>
  );
}
