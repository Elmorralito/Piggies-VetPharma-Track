import { withIdempotency } from "@papita/web-core";

import { apiFetch } from "@/lib/api";

export const RECEIPT_ACCEPT = ".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp";
export const MAX_RECEIPT_BYTES = 10 * 1024 * 1024;

export type PoAttachment = {
  attachment_id: string;
  purchase_order_id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  uploaded_by_user_id: string | null;
  created_at: string;
};

type PoAttachmentContent = PoAttachment & { content_base64: string };

function attachmentsPath(purchaseOrderId: string): string {
  return `procurement/purchase-orders/${purchaseOrderId}/attachments`;
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error ?? new Error("File read failed"));
    reader.onload = () => {
      const dataUrl = String(reader.result ?? "");
      resolve(dataUrl.slice(dataUrl.indexOf(",") + 1));
    };
    reader.readAsDataURL(file);
  });
}

/** First file over the size limit, so callers can reject before uploading anything. */
export function oversizedReceipt(files: readonly File[]): File | undefined {
  return files.find((file) => file.size > MAX_RECEIPT_BYTES);
}

export function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

export async function listReceipts(purchaseOrderId: string): Promise<PoAttachment[]> {
  const body = await apiFetch<{ items: PoAttachment[] }>(attachmentsPath(purchaseOrderId));
  return body.items ?? [];
}

export async function uploadReceipts(purchaseOrderId: string, files: readonly File[]): Promise<PoAttachment[]> {
  const uploaded: PoAttachment[] = [];
  for (const file of files) {
    const content_base64 = await fileToBase64(file);
    uploaded.push(
      await withIdempotency((idempotencyKey) =>
        apiFetch<PoAttachment>(attachmentsPath(purchaseOrderId), {
          method: "POST",
          idempotencyKey,
          body: { filename: file.name, content_base64 },
        }),
      ),
    );
  }
  return uploaded;
}

export async function removeReceipt(purchaseOrderId: string, attachmentId: string): Promise<void> {
  await withIdempotency((idempotencyKey) =>
    apiFetch(`${attachmentsPath(purchaseOrderId)}/${attachmentId}`, {
      method: "DELETE",
      idempotencyKey,
    }),
  );
}

/** Opens the receipt in a new tab; the tab is opened before the fetch so popup blockers allow it. */
export async function openReceipt(purchaseOrderId: string, attachmentId: string): Promise<void> {
  const tab = window.open("", "_blank");
  try {
    const body = await apiFetch<PoAttachmentContent>(`${attachmentsPath(purchaseOrderId)}/${attachmentId}`);
    const binary = atob(body.content_base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    const url = URL.createObjectURL(new Blob([bytes], { type: body.content_type }));
    if (tab) {
      tab.opener = null;
      tab.location.href = url;
    } else {
      const link = document.createElement("a");
      link.href = url;
      link.download = body.filename;
      link.click();
    }
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (err) {
    tab?.close();
    throw err;
  }
}
