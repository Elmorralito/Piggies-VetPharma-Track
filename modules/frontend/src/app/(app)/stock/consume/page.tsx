"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ApiClientError } from "@/lib/errors";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

type VfdOption = { id: string; authorization_code: string; version: number };

export default function ConsumePage() {
  const { selectedBinId } = useSelectedBin();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [vfds, setVfds] = useState<VfdOption[]>([]);
  const [selectedItemId, setSelectedItemId] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [error, setError] = useState<{ title: string; guidance: string; vfd?: boolean } | null>(
    null,
  );
  const [result, setResult] = useState<string | null>(null);

  const selectedItem = items.find((i) => i.id === selectedItemId);
  const needsVfd = Boolean(
    selectedItem?.requires_vfd ?? selectedItem?.medical?.requires_vfd,
  );

  useEffect(() => {
    void (async () => {
      try {
        const data = await apiFetch<{ items: InventoryItem[] }>("items", {
          searchParams: { limit: "200" },
        });
        setItems(data.items ?? []);
        try {
          const vfdData = await apiFetch<{ items?: VfdOption[]; vfds?: VfdOption[] }>(
            "compliance/vfds",
            { searchParams: { limit: "200" } },
          );
          setVfds(vfdData.items ?? vfdData.vfds ?? []);
        } catch {
          setVfds([]);
        }
      } catch (err) {
        setError({ ...formatApiError(err) });
      }
    })();
  }, []);

  useEffect(() => {
    if (!selectedItemId) return;
    void (async () => {
      try {
        const detail = await apiFetch<InventoryItem>(`items/${selectedItemId}`);
        setItems((prev) =>
          prev.map((item) =>
            item.id === selectedItemId
              ? {
                  ...item,
                  ...detail,
                  requires_vfd:
                    detail.requires_vfd ?? detail.medical?.requires_vfd ?? false,
                }
              : item,
          ),
        );
      } catch {
        // Server still enforces VFD on consume.
      }
    })();
  }, [selectedItemId]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setResult(null);
    if (!selectedBinId) {
      setError({
        title: "Bin required",
        guidance: "Select a bin in the location spine before consuming.",
      });
      return;
    }
    const form = new FormData(event.currentTarget);
    const vfdId = String(form.get("vfd_id") || "");
    if (needsVfd && !vfdId) {
      setError({
        title: "VFD required",
        guidance: "Medical products that require a VFD need an explicit VFD id. VFDs are never auto-picked.",
        vfd: true,
      });
      return;
    }

    const confirmed = window.confirm(
      `Consume ${form.get("quantity")} ${form.get("quantity_uom")} of ${selectedItem?.code ?? "item"} from the selected bin${vfdId ? ` under VFD ${vfdId}` : ""}?`,
    );
    if (!confirmed) return;

    try {
      const response = await apiFetch<{ legs: unknown[] }>("stock/consume", {
        method: "POST",
        idempotencyKey,
        body: {
          item_id: selectedItemId,
          bin_id: selectedBinId,
          quantity: String(form.get("quantity")),
          quantity_uom: String(form.get("quantity_uom")),
          occurred_at: new Date().toISOString(),
          vfd_id: vfdId || null,
        },
      });
      setResult(`Consumed. Legs written: ${response.legs?.length ?? 0}`);
      setIdempotencyKey(newIdempotencyKey());
    } catch (err) {
      const formatted = formatApiError(err);
      const vfd =
        err instanceof ApiClientError &&
        (err.errorCode === "VFD_AUTHORIZATION_REQUIRED" ||
          err.errorCode === "VFD_NOT_APPLICABLE");
      setError({ ...formatted, vfd });
      if (
        err instanceof ApiClientError &&
        err.errorCode === "IDEMPOTENCY_KEY_CONFLICT"
      ) {
        setIdempotencyKey(newIdempotencyKey());
      }
    }
  }

  return (
    <div className="space-y-6 max-w-xl">
      <header>
        <h2 className="text-3xl font-semibold">Consume by FEFO</h2>
        <p className="text-ink-muted mt-1">
          Allocation uses earliest expiry, then oldest receipt. Controlled medical products need an
          explicit VFD.
        </p>
      </header>

      {!selectedBinId ? (
        <p className="border border-warn bg-warn-soft px-4 py-3 text-sm">
          Select a bin in the location spine first.
        </p>
      ) : (
        <p className="text-xs code text-ink-muted">Bin {selectedBinId}</p>
      )}

      {error ? (
        <ErrorPanel
          title={error.title}
          guidance={error.guidance}
          complianceHref={error.vfd}
        />
      ) : null}
      {result ? <p className="text-teal-deep text-sm">{result}</p> : null}

      <form onSubmit={onSubmit} className="space-y-3 border border-line bg-surface p-4">
        <label className="block space-y-1">
          <span className="text-sm text-ink-muted">Item</span>
          <select
            required
            value={selectedItemId}
            onChange={(e) => setSelectedItemId(e.target.value)}
            className="w-full border border-line px-2 py-2"
          >
            <option value="">Select item</option>
            {items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.code} — {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-sm text-ink-muted">Quantity</span>
          <input name="quantity" required type="number" step="any" min="0.000001" className="w-full border border-line px-2 py-2" />
        </label>
        <label className="block space-y-1">
          <span className="text-sm text-ink-muted">UoM</span>
          <input
            name="quantity_uom"
            required
            defaultValue={selectedItem?.base_uom ?? ""}
            className="w-full border border-line px-2 py-2"
          />
        </label>
        {needsVfd ? (
          <label className="block space-y-1">
            <span className="text-sm text-ink-muted">VFD (required)</span>
            <select name="vfd_id" required className="w-full border border-line px-2 py-2 code text-xs">
              <option value="">Select VFD</option>
              {vfds.map((vfd) => (
                <option key={vfd.id} value={vfd.id}>
                  {vfd.authorization_code} v{vfd.version}
                </option>
              ))}
            </select>
            {vfds.length === 0 ? (
              <p className="text-xs text-block">
                No VFDs available. <Link href="/compliance" className="underline">Issue one</Link>.
              </p>
            ) : null}
          </label>
        ) : null}
        <button
          type="submit"
          className="bg-teal text-surface-raised px-4 py-2 disabled:opacity-50"
          disabled={!selectedBinId}
        >
          Consume
        </button>
      </form>
    </div>
  );
}
