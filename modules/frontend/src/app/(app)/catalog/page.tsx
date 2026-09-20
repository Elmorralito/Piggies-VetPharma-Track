"use client";

import { FormEvent, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

export default function CatalogPage() {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [itemClass, setItemClass] = useState("supply");

  async function reload() {
    const data = await apiFetch<{ items: InventoryItem[] }>("items", {
      searchParams: { limit: "200" },
    });
    setItems(data.items ?? []);
  }

  useEffect(() => {
    void reload().catch((err) => setError(formatApiError(err)));
  }, []);

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const form = new FormData(event.currentTarget);
    const body: Record<string, unknown> = {
      code: String(form.get("code")),
      name: String(form.get("name")),
      item_class: itemClass,
      base_uom: String(form.get("base_uom")),
    };
    if (itemClass === "medical_product") {
      body.medical = {
        requires_vfd: form.get("requires_vfd") === "on",
        withdrawal_days: Number(form.get("withdrawal_days") || 0),
        storage_condition: String(form.get("storage_condition") || "ambient"),
        controlled_schedule: String(form.get("controlled_schedule") || "") || null,
      };
    }
    try {
      await apiFetch("items", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      event.currentTarget.reset();
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function deactivate(itemId: string) {
    setError(null);
    try {
      await apiFetch(`items/${itemId}/deactivate`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <header>
        <h2 className="text-3xl font-semibold">Catalog</h2>
        <p className="text-ink-muted mt-1">
          Inventory items are never hard-deleted. Reclassify by deactivate + create.
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      <form onSubmit={onCreate} className="space-y-3 border border-line bg-surface p-4">
        <p className="font-medium">Create item</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <input name="code" required placeholder="Code" className="border border-line px-2 py-2" />
          <input name="name" required placeholder="Name" className="border border-line px-2 py-2" />
          <select
            value={itemClass}
            onChange={(e) => setItemClass(e.target.value)}
            className="border border-line px-2 py-2"
          >
            <option value="supply">Supply</option>
            <option value="feed_ingredient">Feed ingredient</option>
            <option value="medical_product">Medical product</option>
          </select>
          <input name="base_uom" required placeholder="Base UoM" className="border border-line px-2 py-2" />
        </div>
        {itemClass === "medical_product" ? (
          <div className="grid sm:grid-cols-2 gap-3 border-t border-line pt-3">
            <label className="flex items-center gap-2 text-sm">
              <input name="requires_vfd" type="checkbox" /> Requires VFD
            </label>
            <input
              name="withdrawal_days"
              type="number"
              min={0}
              defaultValue={0}
              placeholder="Withdrawal days"
              className="border border-line px-2 py-2"
            />
            <select name="storage_condition" className="border border-line px-2 py-2" defaultValue="ambient">
              <option value="ambient">Ambient</option>
              <option value="refrigerated">Refrigerated</option>
              <option value="frozen">Frozen</option>
            </select>
            <input
              name="controlled_schedule"
              placeholder="Controlled schedule (optional)"
              className="border border-line px-2 py-2"
            />
          </div>
        ) : null}
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2">
          Create item
        </button>
      </form>

      <table className="w-full text-sm border border-line bg-surface-raised">
        <thead className="text-left text-ink-muted">
          <tr>
            <th className="px-3 py-2">Code</th>
            <th className="px-3 py-2">Name</th>
            <th className="px-3 py-2">Class</th>
            <th className="px-3 py-2">UoM</th>
            <th className="px-3 py-2" />
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id} className="border-t border-line">
              <td className="px-3 py-2 code text-xs">{item.code}</td>
              <td className="px-3 py-2">{item.name}</td>
              <td className="px-3 py-2">{item.item_class}</td>
              <td className="px-3 py-2">{item.base_uom}</td>
              <td className="px-3 py-2 text-right">
                {item.is_active ? (
                  <button
                    type="button"
                    onClick={() => void deactivate(item.id)}
                    className="text-block text-xs underline"
                  >
                    Deactivate
                  </button>
                ) : (
                  <span className="text-xs text-ink-muted">Inactive</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
