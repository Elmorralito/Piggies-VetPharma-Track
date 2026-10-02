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
    <div className="ml-2 border-l border-line pl-3 space-y-1">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs font-medium text-ink-muted">{p.receipts}</span>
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
        <ul className="space-y-1">
          {receipts.map((receipt) => (
            <li key={receipt.attachment_id} className="flex flex-wrap items-center gap-2 text-xs">
              <span className="code">{receipt.filename}</span>
              <span className="text-ink-muted">{formatBytes(receipt.size_bytes)}</span>
              <button
                type="button"
                className="underline text-teal"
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
                className="underline text-block"
                disabled={busy}
                onClick={() => void remove(receipt.attachment_id)}
              >
                {p.removeReceipt}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
