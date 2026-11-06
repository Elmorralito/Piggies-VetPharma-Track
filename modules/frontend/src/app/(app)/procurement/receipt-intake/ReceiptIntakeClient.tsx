"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import {
  TablePagination,
  TablePrefsControl,
  TableSortHeader,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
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
  supplier_id: string;
  destination_site_id: string;
  destination_barn_id: string;
  state: string;
  document: ReceiptDocument | null;
  extraction: ExtractionSummary | null;
};

function receiptStateLabel(
  state: string,
  labels: {
    receiptStateUploaded: string;
    receiptStateExtracting: string;
    receiptStateNeedsReview: string;
    receiptStatePendingApproval: string;
    receiptStateApprovedForApply: string;
    receiptStateFinalized: string;
    receiptStateFailed: string;
    receiptStateCancelled: string;
  },
): string {
  switch (state) {
    case "uploaded":
      return labels.receiptStateUploaded;
    case "extracting":
      return labels.receiptStateExtracting;
    case "needs_review":
      return labels.receiptStateNeedsReview;
    case "pending_approval":
      return labels.receiptStatePendingApproval;
    case "approved_for_apply":
      return labels.receiptStateApprovedForApply;
    case "finalized":
      return labels.receiptStateFinalized;
    case "failed":
      return labels.receiptStateFailed;
    case "cancelled":
      return labels.receiptStateCancelled;
    default:
      return state;
  }
}

type DraftLine = {
  description: string;
  quantity: string;
  unit_cost: string | null;
  included: boolean;
  reason: string;
};

type DraftOrder = {
  purchase_order_id: string | null;
  po_number: string | null;
  created: boolean;
  lines: DraftLine[];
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
  const { sites, auth } = useSelectedBin();
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [supplierId, setSupplierId] = useState("");
  const [siteId, setSiteId] = useState("");
  const [barnId, setBarnId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<ReceiptImport | null>(null);
  const [history, setHistory] = useState<ReceiptImport[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [draftOrder, setDraftOrder] = useState<DraftOrder | null>(null);
  const draftedId = useRef<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [provisioning, setProvisioning] = useState(false);

  const supplierById = useMemo(() => {
    const map: Record<string, Supplier> = {};
    for (const supplier of suppliers) map[supplier.id] = supplier;
    return map;
  }, [suppliers]);

  const barnById = useMemo(() => {
    const map: Record<string, { label: string; siteId: string }> = {};
    for (const site of sites) {
      for (const barn of site.barns) {
        map[barn.id] = { label: locationLabel(barn), siteId: site.id };
      }
    }
    return map;
  }, [sites]);

  const siteById = useMemo(() => {
    const map: Record<string, string> = {};
    for (const site of sites) {
      if (site.is_active) map[site.id] = locationLabel(site);
    }
    return map;
  }, [sites]);

  const historyColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "file", label: p.receiptIntakeFile, defaultOrder: 0 },
      { id: "supplier", label: p.receiptIntakeSupplier, defaultOrder: 1 },
      { id: "site", label: p.receiptIntakeSite, defaultOrder: 2 },
      { id: "barn", label: p.receiptIntakeBarn, defaultOrder: 3 },
      { id: "state", label: p.receiptIntakeState, defaultOrder: 4 },
      { id: "pages", label: p.receiptIntakePages, defaultOrder: 5 },
      { id: "actions", label: "", pinned: "last", sortable: false },
    ],
    [
      p.receiptIntakeBarn,
      p.receiptIntakeFile,
      p.receiptIntakePages,
      p.receiptIntakeSite,
      p.receiptIntakeState,
      p.receiptIntakeSupplier,
    ],
  );
  const historyPrefs = useTablePrefs("procurement.receipt-intake", historyColumns, {
    userId: auth.user_id,
  });
  const sortedHistory = useMemo(
    () =>
      historyPrefs.sortRows(history, (item, columnId) => {
        switch (columnId) {
          case "file":
            return item.document?.original_filename ?? item.id;
          case "supplier":
            return supplierById[item.supplier_id]?.name ?? "";
          case "site":
            return siteById[item.destination_site_id] ?? "";
          case "barn":
            return barnById[item.destination_barn_id]?.label ?? "";
          case "state":
            return receiptStateLabel(item.state, p);
          case "pages":
            return item.document?.page_count ?? 0;
          default:
            return "";
        }
      }),
    [history, historyPrefs.sort, historyPrefs.sortRows, p, supplierById, siteById, barnById],
  );
  const historyPaging = usePagedList(sortedHistory, historyPrefs.pageSize);

  const activeSites = useMemo(() => sites.filter((site) => site.is_active), [sites]);
  const barns = useMemo(() => {
    const site = activeSites.find((item) => item.id === siteId);
    return (site?.barns ?? []).filter((barn) => barn.is_active);
  }, [activeSites, siteId]);

  function syncFormFromImport(item: ReceiptImport) {
    setSupplierId(item.supplier_id);
    setSiteId(item.destination_site_id);
    setBarnId(item.destination_barn_id);
  }

  async function refreshDraftOrder(importId: string) {
    const body = await apiFetch<DraftOrder>(`procurement/receipt-imports/${importId}/purchase-order`, {
      method: "POST",
      idempotencyKey: newIdempotencyKey(),
      body: {},
    });
    setDraftOrder(body);
    draftedId.current = importId;
    if (body.created) setNotice(p.receiptDraftCreated);
    else if (body.purchase_order_id) setNotice(p.receiptDraftExisting);
    else if (body.lines.length > 0) setNotice(p.receiptDraftNone);
    return body;
  }

  function openSavedImport(item: ReceiptImport) {
    setError(null);
    setNotice(null);
    draftedId.current = null;
    setDraftOrder(null);
    syncFormFromImport(item);
    setResult(item);
  }

  async function provisionCatalog() {
    if (!result) return;
    setProvisioning(true);
    setError(null);
    try {
      await apiFetch(`procurement/receipt-imports/${result.id}/catalog-lines`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setNotice(p.receiptProvisionDone);
      draftedId.current = null;
      await refreshDraftOrder(result.id);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setProvisioning(false);
    }
  }

  const hasUnmatchedLines =
    draftOrder?.lines.some((line) => line.reason === "unmatched" && line.unit_cost) ?? false;

  function loadHistory() {
    apiFetch<{ items: ReceiptImport[] }>("procurement/receipt-imports", { searchParams: { limit: "50" } })
      .then((body) => setHistory(body.items))
      .catch((err: unknown) => setError(formatApiError(err)));
  }

  useEffect(() => {
    loadHistory();
  }, []);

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

  useEffect(() => {
    if (!result || result.state !== "needs_review") return;
    if (draftedId.current === result.id) return;
    draftedId.current = result.id;
    apiFetch<DraftOrder>(`procurement/receipt-imports/${result.id}/purchase-order`, {
      method: "POST",
      idempotencyKey: newIdempotencyKey(),
      body: {},
    })
      .then((body) => {
        setDraftOrder(body);
        if (body.created) setNotice(p.receiptDraftCreated);
        else if (body.purchase_order_id) setNotice(p.receiptDraftExisting);
        else if (body.lines.length > 0) setNotice(p.receiptDraftNone);
      })
      .catch((err: unknown) => {
        draftedId.current = null;
        setError(formatApiError(err));
      });
  }, [p.receiptDraftCreated, p.receiptDraftExisting, p.receiptDraftNone, result]);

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
      loadHistory();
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
    setNotice(null);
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
      loadHistory();
    } catch (err) {
      const existingId =
        err instanceof ApiClientError && err.errorCode === "DUPLICATE_RECEIPT_DOCUMENT"
          ? err.details.receipt_import_id
          : null;
      if (typeof existingId === "string" && existingId) {
        try {
          const existing = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${existingId}`);
          setResult(existing);
          setNotice(p.receiptIntakeDuplicateOpened);
          loadHistory();
        } catch (openErr) {
          setError(formatApiError(openErr));
        }
      }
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
      if (typeof existingId !== "string") setError(formatApiError(err));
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
      {notice ? <p className="vp-success text-sm font-medium">{notice}</p> : null}

      <form onSubmit={onSubmit} className="grid gap-x-4 gap-y-5 vp-panel sm:grid-cols-2 lg:grid-cols-3">
        <FormField label={p.receiptIntakeSupplier} description={p.receiptIntakeSupplierHelp}>
          <select
            required
            value={supplierId}
            onChange={(event) => setSupplierId(event.target.value)}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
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
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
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
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="">{p.receiptIntakeBarn}</option>
            {barns.map((barn) => (
              <option key={barn.id} value={barn.id}>
                {locationLabel(barn)}
              </option>
            ))}
          </select>
        </FormField>
        <div className="sm:col-span-2 lg:col-span-3">
          <FormField label={p.receiptIntakePdf} description={p.receiptIntakePdfHelp}>
            <input
              required
              type="file"
              accept="application/pdf,.pdf"
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm file:mr-3 file:border-0 file:bg-teal-soft file:px-2.5 file:py-1 file:text-teal-deep"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          </FormField>
        </div>
        <div className="flex items-center gap-3 border-t border-line/70 pt-4 sm:col-span-2 lg:col-span-3">
          <button
            type="submit"
            disabled={busy || suppliers.length === 0}
            className="min-h-11 bg-teal px-5 py-2 text-sm font-medium text-surface-raised transition-colors hover:bg-teal-deep disabled:opacity-40"
          >
            {busy ? p.receiptIntakeWorking : p.receiptIntakeSubmit}
          </button>
          {file ? <span className="min-w-0 truncate text-xs text-ink-muted">{file.name}</span> : null}
        </div>
      </form>

      {result?.document ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="vp-panel space-y-2 text-sm">
            <h3 className="font-medium">{p.receiptIntakeResult}</h3>
            <p>
              {p.receiptIntakeState}: {receiptStateLabel(result.state, p)}
            </p>
            <p className="text-ink-muted">{p.receiptIntakeOpenSync}</p>
            <p>
              {p.receiptIntakeSupplier}:{" "}
              <span className="text-ink">{supplierById[result.supplier_id]?.name ?? "—"}</span>
            </p>
            <p>
              {p.receiptIntakeSite}:{" "}
              <span className="text-ink">{siteById[result.destination_site_id] ?? "—"}</span>
            </p>
            <p>
              {p.receiptIntakeBarn}:{" "}
              <span className="text-ink">{barnById[result.destination_barn_id]?.label ?? "—"}</span>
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
            {draftOrder?.lines.length ? (
              <div>
                <p className="font-medium">{p.receiptDraftLines}</p>
                {hasUnmatchedLines && result.state === "needs_review" ? (
                  <button
                    type="button"
                    disabled={provisioning || busy}
                    title={p.receiptProvisionCatalogHelp}
                    className="mt-2 w-fit min-h-9 border border-line px-3 py-1.5 text-xs disabled:opacity-40"
                    onClick={() => void provisionCatalog()}
                  >
                    {provisioning ? p.receiptIntakeWorking : p.receiptProvisionCatalog}
                  </button>
                ) : null}
                <ul className="mt-1 max-h-64 space-y-1 overflow-y-auto border border-line p-2">
                  {draftOrder.lines.map((line) => (
                    <li key={`${line.description}-${line.quantity}`} className="text-xs">
                      <span className="font-medium">{line.description}</span>
                      {" · "}
                      <span className="font-mono">{line.quantity}</span>
                      {" · "}
                      {line.reason === "included"
                        ? p.receiptDraftIncluded
                        : line.reason === "no_price"
                          ? p.receiptDraftNoPrice
                          : line.reason === "submission_blocked"
                            ? p.receiptDraftBlocked
                            : p.receiptDraftUnmatched}
                    </li>
                  ))}
                </ul>
              </div>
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

      <section className="vp-panel space-y-4">
        <div className="flex items-baseline justify-between gap-3">
          <p className="font-semibold tracking-tight text-balance">{p.receiptIntakeHistory}</p>
          {history.length > 0 ? (
            <TablePrefsControl prefs={historyPrefs} labels={t.tablePrefs} />
          ) : null}
        </div>
        {history.length === 0 ? (
          <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
            {p.receiptIntakeHistoryEmpty}
          </p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm vp-list [content-visibility:auto]">
                <thead className="text-left text-ink-muted">
                  <tr>
                    {historyPrefs.visibleColumns.map((col) => (
                      <th
                        key={col.id}
                        className={`px-3 py-2 ${col.pinned === "last" ? "text-right" : ""}`}
                      >
                        {col.pinned === "last" ? null : (
                          <TableSortHeader
                            label={col.label}
                            columnId={col.id}
                            sort={historyPrefs.sort}
                            sortable={col.sortable !== false}
                            onCycle={historyPrefs.cycleSort}
                          />
                        )}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {historyPaging.pageRows.map((item) => {
                    const filename = item.document?.original_filename;
                    const supplier = supplierById[item.supplier_id];
                    const open = result?.id === item.id;
                    return (
                      <tr
                        key={item.id}
                        className={`border-t border-line align-top ${open ? "bg-teal-soft/50" : ""}`}
                      >
                        {historyPrefs.visibleColumns.map((col) => {
                          if (col.id === "file") {
                            return (
                              <td key={col.id} className="px-3 py-2 min-w-0 max-w-[22rem]">
                                {filename ? (
                                  <p className="font-medium text-ink break-words">{filename}</p>
                                ) : (
                                  <p className="code text-ink">{item.id.slice(0, 8)}</p>
                                )}
                              </td>
                            );
                          }
                          if (col.id === "supplier") {
                            return (
                              <td key={col.id} className="px-3 py-2 text-ink">
                                {supplier ? supplier.name : "—"}
                              </td>
                            );
                          }
                          if (col.id === "site") {
                            return (
                              <td key={col.id} className="px-3 py-2 text-ink">
                                {siteById[item.destination_site_id] ?? "—"}
                              </td>
                            );
                          }
                          if (col.id === "barn") {
                            return (
                              <td key={col.id} className="px-3 py-2 text-ink">
                                {barnById[item.destination_barn_id]?.label ?? "—"}
                              </td>
                            );
                          }
                          if (col.id === "state") {
                            return (
                              <td key={col.id} className="px-3 py-2 text-ink">
                                {receiptStateLabel(item.state, p)}
                              </td>
                            );
                          }
                          if (col.id === "pages") {
                            return (
                              <td key={col.id} className="px-3 py-2 text-ink">
                                {item.document ? item.document.page_count : "—"}
                              </td>
                            );
                          }
                          if (col.id === "actions") {
                            return (
                              <td key={col.id} className="px-3 py-2 text-right">
                                <button
                                  type="button"
                                  className="inline-flex min-h-9 items-center underline text-teal underline-offset-2"
                                  onClick={() => {
                                    apiFetch<ReceiptImport>(`procurement/receipt-imports/${item.id}`)
                                      .then((body) => openSavedImport(body))
                                      .catch((err: unknown) => setError(formatApiError(err)));
                                  }}
                                >
                                  {p.receiptIntakeOpen}
                                </button>
                              </td>
                            );
                          }
                          return <td key={col.id} className="px-3 py-2" />;
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <TablePagination
              labels={t.tablePagination}
              pageIndex={historyPaging.pageIndex}
              pageCount={historyPaging.pageCount}
              total={historyPaging.total}
              pageSize={historyPaging.pageSize}
              onPageChange={historyPaging.setPageIndex}
            />
          </>
        )}
      </section>
    </div>
  );
}
