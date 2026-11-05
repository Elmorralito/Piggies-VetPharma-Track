"use client";

import { ChangeEvent, useEffect, useState } from "react";

import { useMessages } from "@/i18n/LocaleProvider";
import { formatApiError } from "@/lib/api";

import {
  formatBytes,
  listReceipts,
  openReceipt,
  oversizedReceipt,
  removeReceipt,
  RECEIPT_ACCEPT,
  uploadReceipts,
  type PoAttachment,
} from "./receipts";

type Props = {
  purchaseOrderId: string;
  onError: (error: { title: string; guidance: string }) => void;
};

/** Receipt / invoice files on one purchase order: list, open, attach, remove. */
export function PoReceipts({ purchaseOrderId, onError }: Props) {
  const t = useMessages();
  const p = t.procurement;
  const [receipts, setReceipts] = useState<PoAttachment[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    listReceipts(purchaseOrderId)
      .then((items) => {
        if (active) setReceipts(items);
      })
      .catch((err) => onError(formatApiError(err)));
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when the PO changes
  }, [purchaseOrderId]);

  async function attach(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const files = Array.from(input.files ?? []);
    input.value = "";
    if (files.length === 0) return;
    const tooLarge = oversizedReceipt(files);
    if (tooLarge) {
      onError({ title: p.receipts, guidance: p.receiptTooLarge.replace("{name}", tooLarge.name) });
      return;
    }
    setBusy(true);
    try {
      const uploaded = await uploadReceipts(purchaseOrderId, files);
      setReceipts((current) => [...(current ?? []), ...uploaded]);
    } catch (err) {
      onError(formatApiError(err));
      setReceipts(await listReceipts(purchaseOrderId).catch(() => receipts));
    } finally {
      setBusy(false);
    }
  }

  async function remove(attachmentId: string) {
    setBusy(true);
    try {
      await removeReceipt(purchaseOrderId, attachmentId);
      setReceipts((current) => (current ?? []).filter((r) => r.attachment_id !== attachmentId));
    } catch (err) {
      onError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-2 border-t border-line/80 pt-4">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h3 className="text-sm font-medium text-ink">{p.receipts}</h3>
        <label className={`underline text-teal text-xs cursor-pointer ${busy ? "opacity-40 pointer-events-none" : ""}`}>
          {busy ? p.uploadingReceipts : p.attachReceipt}
          <input
            type="file"
            multiple
            accept={RECEIPT_ACCEPT}
            className="sr-only"
            disabled={busy}
            onChange={(event) => void attach(event)}
          />
        </label>
      </div>
      {receipts && receipts.length === 0 ? <p className="text-xs text-ink-muted">{p.noReceipts}</p> : null}
      {receipts && receipts.length > 0 ? (
        <ul className="divide-y divide-line/70 border border-line/80">
          {receipts.map((receipt) => (
            <li key={receipt.attachment_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-xs">
              <span className="code min-w-0 break-all text-ink">{receipt.filename}</span>
              <span className="text-ink-muted">{formatBytes(receipt.size_bytes)}</span>
              <span className="ml-auto flex items-center gap-3">
                <button
                  type="button"
                  className="underline text-teal underline-offset-2"
                  onClick={() =>
                    void openReceipt(purchaseOrderId, receipt.attachment_id).catch((err) =>
                      onError(formatApiError(err)),
                    )
                  }
                >
                  {p.openReceipt}
                </button>
                <button
                  type="button"
                  className="underline text-block underline-offset-2"
                  disabled={busy}
                  onClick={() => void remove(receipt.attachment_id)}
                >
                  {p.removeReceipt}
                </button>
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
