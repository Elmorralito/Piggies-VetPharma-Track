"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { locationLabel } from "@/lib/locationLabel";

const MAX_PDF_BYTES = 10 * 1024 * 1024;

type Supplier = { id: string; code: string; name: string; is_active?: boolean };

type ReceiptDocument = {
  bundle_id: string;
  sha256: string;
  byte_size: number;
  page_count: number;
  original_filename: string;
};

type ExtractionLine = { page_number: number; line_index: number; raw_text: string };
type ExtractionTotal = { label: string; amount_text: string; scope: string };

type ExtractionSummary = {
  status: string;
  blocking_codes: string[];
  submission_blocked: boolean;
  invoice_numbers: string[];
  lines: ExtractionLine[];
  totals: ExtractionTotal[];
};

type DocumentContent = { content_base64: string; mime_type: string };

const CANCELLABLE = new Set(["uploaded", "needs_review", "failed", "pending_approval", "approved_for_apply"]);

type ReceiptImport = {
  id: string;
  state: string;
  document: ReceiptDocument | null;
  extraction: ExtractionSummary | null;
};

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

export function ReceiptIntakeClient() {
  const t = useMessages();
  const p = t.procurement;
  const { sites } = useSelectedBin();
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [supplierId, setSupplierId] = useState("");
  const [siteId, setSiteId] = useState("");
  const [barnId, setBarnId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<ReceiptImport | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

  const activeSites = useMemo(() => sites.filter((site) => site.is_active), [sites]);
  const barns = useMemo(() => {
    const site = activeSites.find((item) => item.id === siteId);
    return (site?.barns ?? []).filter((barn) => barn.is_active);
  }, [activeSites, siteId]);

  useEffect(() => {
    let cancelled = false;
    apiFetch<{ items: Supplier[] }>("procurement/suppliers", { searchParams: { limit: "100" } })
      .then((body) => {
        if (!cancelled) setSuppliers(body.items.filter((item) => item.is_active !== false));
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(formatApiError(err));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!barns.some((barn) => barn.id === barnId)) setBarnId(barns[0]?.id ?? "");
  }, [barns, barnId]);

  const importId = result?.id ?? null;
  const importState = result?.state ?? null;
  const bundleId = result?.document?.bundle_id ?? null;

  useEffect(() => {
    if (!importId || importState !== "extracting") return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      apiFetch<ReceiptImport>(`procurement/receipt-imports/${importId}`)
        .then((body) => {
          if (!cancelled) setResult(body);
        })
        .catch((err: unknown) => {
          if (!cancelled) setError(formatApiError(err));
        });
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [importId, importState]);

  useEffect(() => {
    if (!importId || !bundleId) {
      setPreviewUrl((current) => {
        if (current) URL.revokeObjectURL(current);
        return null;
      });
      return;
    }
    let objectUrl = "";
    let cancelled = false;
    apiFetch<DocumentContent>(`procurement/receipt-imports/${importId}/document/content`)
      .then((body) => {
        if (cancelled) return;
        const bytes = Uint8Array.from(atob(body.content_base64), (char) => char.charCodeAt(0));
        objectUrl = URL.createObjectURL(new Blob([bytes], { type: body.mime_type || "application/pdf" }));
        setPreviewUrl(objectUrl);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(formatApiError(err));
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [importId, bundleId]);

  async function onCancel() {
    if (!result) return;
    setCancelling(true);
    setError(null);
    try {
      const cancelled = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${result.id}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
      });
      setResult(cancelled);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setCancelling(false);
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!file) return;
    if (file.size > MAX_PDF_BYTES) {
      setError({ title: p.receiptIntakeTooLarge, guidance: p.receiptIntakePdfHelp });
      return;
    }
    setBusy(true);
    let draftId: string | null = null;
    try {
      const created = await apiFetch<ReceiptImport>("procurement/receipt-imports", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          supplier_id: supplierId,
          destination_site_id: siteId,
          destination_barn_id: barnId,
        },
      });
      draftId = created.id;
      const content_base64 = await fileToBase64(file);
      const attached = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${created.id}/document`, {
        method: "PUT",
        idempotencyKey: newIdempotencyKey(),
        body: { filename: file.name, content_base64 },
      });
      setResult(attached);
    } catch (err) {
      if (draftId) {
        try {
          await apiFetch<ReceiptImport>(`procurement/receipt-imports/${draftId}/cancel`, {
            method: "POST",
            idempotencyKey: newIdempotencyKey(),
          });
        } catch {
          /* attach failure already cancelled an empty draft */
        }
      }
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-8 w-full min-w-0 max-w-5xl">
      <header>
        <p className="text-sm">
          <Link href="/procurement" className="font-medium text-teal-deep underline underline-offset-2">
            {p.title}
          </Link>
        </p>
        <ModuleTitle title={p.receiptIntakeTitle} helpSlug="receipt-intake" className="mt-2" />
        <p className="text-ink-muted mt-1.5 leading-relaxed">{p.receiptIntakeSubtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      <form onSubmit={onSubmit} className="grid gap-4 vp-panel">
        <FormField label={p.receiptIntakeSupplier} description={p.receiptIntakeSupplierHelp}>
          <select
            required
            value={supplierId}
            onChange={(event) => setSupplierId(event.target.value)}
            className="w-full border border-line px-2.5 py-2"
          >
            <option value="">{p.receiptIntakeSupplier}</option>
            {suppliers.map((supplier) => (
              <option key={supplier.id} value={supplier.id}>
                {supplier.code} — {supplier.name}
              </option>
            ))}
          </select>
        </FormField>
        <FormField label={p.receiptIntakeSite} description={p.receiptIntakeSiteHelp}>
          <select
            required
            value={siteId}
            onChange={(event) => setSiteId(event.target.value)}
            className="w-full border border-line px-2.5 py-2"
          >
            <option value="">{p.receiptIntakeSite}</option>
            {activeSites.map((site) => (
              <option key={site.id} value={site.id}>
                {locationLabel(site)}
              </option>
            ))}
          </select>
        </FormField>
        <FormField label={p.receiptIntakeBarn} description={p.receiptIntakeBarnHelp}>
          <select
            required
            value={barnId}
            onChange={(event) => setBarnId(event.target.value)}
            className="w-full border border-line px-2.5 py-2"
          >
            <option value="">{p.receiptIntakeBarn}</option>
            {barns.map((barn) => (
              <option key={barn.id} value={barn.id}>
                {locationLabel(barn)}
              </option>
            ))}
          </select>
        </FormField>
        <FormField label={p.receiptIntakePdf} description={p.receiptIntakePdfHelp}>
          <input
            required
            type="file"
            accept="application/pdf,.pdf"
            className="w-full border border-line px-2.5 py-2 text-sm"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
        </FormField>
        <button
          type="submit"
          disabled={busy || suppliers.length === 0}
          className="w-fit bg-teal text-surface-raised px-4 py-2 disabled:opacity-40"
        >
          {busy ? p.receiptIntakeWorking : p.receiptIntakeSubmit}
        </button>
      </form>

      {result?.document ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="vp-panel space-y-2 text-sm">
            <h3 className="font-medium">{p.receiptIntakeResult}</h3>
            <p>
              {p.receiptIntakeState}: <span className="font-mono">{result.state}</span>
            </p>
            <p>{result.document.original_filename}</p>
            <p>
              {p.receiptIntakePages}: {result.document.page_count}
            </p>
            <p className="break-all">
              {p.receiptIntakeChecksum}: <span className="font-mono">{result.document.sha256}</span>
            </p>
            {result.state === "extracting" ? <p>{p.receiptIntakeReading}</p> : null}
            {result.extraction?.invoice_numbers?.length ? (
              <p>
                {p.receiptIntakeInvoices}:{" "}
                <span className="font-mono">{result.extraction.invoice_numbers.join(", ")}</span>
              </p>
            ) : null}
            {result.extraction?.submission_blocked ? <p>{p.receiptIntakeBlocked}</p> : null}
            {result.extraction && result.extraction.blocking_codes.length > 0 ? (
              <p>
                {p.receiptIntakeCodes}:{" "}
                <span className="font-mono">{result.extraction.blocking_codes.join(", ")}</span>
              </p>
            ) : null}
            {result.extraction?.lines?.length ? (
              <div>
                <p className="font-medium">{p.receiptIntakeLines}</p>
                <ul className="mt-1 max-h-64 space-y-1 overflow-y-auto border border-line p-2">
                  {result.extraction.lines.map((line) => (
                    <li key={`${line.page_number}-${line.line_index}`} className="font-mono text-xs">
                      <span className="text-ink-muted">p{line.page_number}</span> {line.raw_text}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {result.extraction?.totals?.some((total) => total.amount_text) ? (
              <div>
                <p className="font-medium">{p.receiptIntakeTotals}</p>
                <ul className="mt-1 space-y-1">
                  {result.extraction.totals
                    .filter((total) => total.amount_text)
                    .map((total, index) => (
                      <li key={`${total.scope}-${total.label}-${index}`}>
                        {total.label} <span className="font-mono">{total.amount_text}</span>
                      </li>
                    ))}
                </ul>
              </div>
            ) : null}
            {CANCELLABLE.has(result.state) ? (
              <button
                type="button"
                onClick={onCancel}
                disabled={cancelling}
                className="w-fit border border-line px-4 py-2 disabled:opacity-40"
              >
                {cancelling ? p.receiptIntakeCancelling : p.receiptIntakeCancel}
              </button>
            ) : null}
          </section>
          <section className="vp-panel space-y-2">
            <h3 className="font-medium text-sm">{p.receiptIntakePreview}</h3>
            {previewUrl ? (
              <iframe title={p.receiptIntakePreview} src={previewUrl} className="h-[32rem] w-full border border-line" />
            ) : (
              <p className="text-sm text-ink-muted">{p.receiptIntakeQueued}</p>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}
