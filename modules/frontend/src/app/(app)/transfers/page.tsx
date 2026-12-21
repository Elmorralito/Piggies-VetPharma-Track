"use client";


import { Select } from "@/components/Select";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { StatusToneChip } from "@/components/StatusToneChip";
import {
  PrefsTable,
  PrefsTablePanel,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import type { ReceiptStatusTone } from "@/lib/receiptStatusTones";
import { getInventoryItems } from "@/lib/referenceData";
import type { InventoryItem } from "@/lib/types";

const EMPTY_ITEMS: InventoryItem[] = [];
const EMPTY_TRANSFERS: Transfer[] = [];

function formatTransferQty(value: string, locale: string): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return value;
  return new Intl.NumberFormat(locale === "es_LATAM" ? "es-CO" : "en-US", {
    maximumFractionDigits: 6,
  }).format(n);
}

type Transfer = {
  transfer_id: string;
  status: string;
  item_id: string;
  lot_id: string;
  destination_lot_id?: string | null;
  source_bin_id: string;
  destination_bin_id: string;
  quantity: string;
  quantity_uom: string;
  entered_quantity?: string | null;
  entered_uom?: string | null;
  outbound_transaction_id: string | null;
  inbound_transaction_id: string | null;
};

const TRANSFER_STATUS_TONES: Record<string, ReceiptStatusTone> = {
  initiated: "info",
  completed: "ok",
  cancelled: "neutral",
};

export default function TransfersPage() {
  const t = useMessages();
  const { locale } = useLocale();
  const c = t.common;
  const tr = t.transfers;
  const { selectedBinId, sites, settings, auth } = useSelectedBin();
  const queryClient = useQueryClient();
  const queryKeys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const transfersResource = useMemo(() => queryKeys.resource("transfers"), [queryKeys]);
  const [actionError, setActionError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const transfersQuery = useQuery({
    queryKey: useMemo(() => transfersResource.list(), [transfersResource]),
    enabled: settings.transfers_module_enabled,
    queryFn: async () => {
      const i = await getInventoryItems();
      const all: Transfer[] = [];
      let cursor = "";
      for (;;) {
        const page = await apiFetch<{ items: Transfer[]; next_cursor: string | null }>("transfers", {
          searchParams: {
            limit: "200",
            ...(cursor ? { cursor } : {}),
          },
        });
        all.push(...(page.items ?? []));
        cursor = page.next_cursor ?? "";
        if (!cursor || all.length >= 5000) break;
      }
      return { items: i, transfers: all };
    },
  });

  const items = transfersQuery.data?.items ?? EMPTY_ITEMS;
  const transfers = transfersQuery.data?.transfers ?? EMPTY_TRANSFERS;
  const loading = transfersQuery.isFetching;
  const error =
    actionError ?? (transfersQuery.error ? formatApiError(transfersQuery.error) : null);

  const bins = useMemo(
    () =>
      sites.flatMap((s) =>
        s.barns.flatMap((b) =>
          b.pens.flatMap((p) =>
            p.bins.map((bin) => ({
              ...bin,
              siteId: s.id,
              label: `${s.name} / ${b.name} / ${p.name} / ${bin.name}`,
            })),
          ),
        ),
      ),
    [sites],
  );
  const binById = useMemo(() => new Map(bins.map((b) => [b.id, b])), [bins]);
  const itemById = useMemo(() => new Map(items.map((i) => [i.id, i])), [items]);

  const [seed, setSeed] = useState({ item: "", sourceSite: "", destSite: "" });
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setSeed({
      item: params.get("item_id") ?? "",
      sourceSite: params.get("source_site_id") ?? "",
      destSite: params.get("destination_site_id") ?? "",
    });
  }, []);
  const seedSource = bins.find((bin) => bin.siteId === seed.sourceSite)?.id ?? selectedBinId ?? "";
  const seedDestination = bins.find((bin) => bin.siteId === seed.destSite)?.id ?? "";

  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "product", label: tr.colProduct, defaultOrder: 0, dataType: "text" },
      { id: "from", label: tr.colFrom, defaultOrder: 1, dataType: "text" },
      { id: "to", label: tr.colTo, defaultOrder: 2, dataType: "text" },
      { id: "quantity", label: tr.colQuantity, defaultOrder: 3, dataType: "number" },
      {
        id: "status",
        label: c.status,
        defaultOrder: 4,
        dataType: "select",
        filterOptions: [
          { value: "initiated", label: tr.status.initiated ?? "initiated" },
          { value: "completed", label: tr.status.completed ?? "completed" },
          { value: "cancelled", label: tr.status.cancelled ?? "cancelled" },
        ],
      },
      { id: "outbound", label: tr.colOutbound, defaultOrder: 5, dataType: "text" },
      { id: "inbound", label: tr.colInbound, defaultOrder: 6, dataType: "text" },
    ],
    [c.status, tr.colFrom, tr.colInbound, tr.colOutbound, tr.colProduct, tr.colQuantity, tr.colTo, tr.status],
  );

  const prefs = useTablePrefs("transfers.recent.v3", columns, {
    userId: auth.user_id,
  });

  const sorted = useMemo(
    () =>
      prefs.filterAndSortRows(
        transfers,
        (row, columnId) => {
          switch (columnId) {
            case "product":
              return itemById.get(row.item_id)?.name ?? row.item_id;
            case "from":
              return binById.get(row.source_bin_id)?.label ?? row.source_bin_id;
            case "to":
              return binById.get(row.destination_bin_id)?.label ?? row.destination_bin_id;
            case "quantity":
              return Number(row.quantity ?? 0) || 0;
            case "status":
              return tr.status[row.status] ?? row.status;
            case "outbound":
              return row.outbound_transaction_id ?? "";
            case "inbound":
              return row.inbound_transaction_id ?? "";
            default:
              return "";
          }
        },
        (row, columnId) => {
          switch (columnId) {
            case "product": {
              const item = itemById.get(row.item_id);
              return [item?.name, item?.code, row.transfer_id].filter(Boolean).join(" ");
            }
            case "from": {
              const bin = binById.get(row.source_bin_id);
              return bin ? `${bin.name ?? ""} ${bin.label ?? ""}`.trim() : row.source_bin_id;
            }
            case "to": {
              const bin = binById.get(row.destination_bin_id);
              return bin ? `${bin.name ?? ""} ${bin.label ?? ""}`.trim() : row.destination_bin_id;
            }
            case "quantity":
              return Number(row.quantity ?? 0);
            case "status":
              return row.status;
            case "outbound":
              return row.outbound_transaction_id ?? "";
            case "inbound":
              return row.inbound_transaction_id ?? "";
            default:
              return "";
          }
        },
      ),
    [binById, itemById, prefs, tr.status, transfers],
  );

  const paging = usePagedList(sorted, prefs.pageSize);

  const initiateMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, unknown>((body, idempotencyKey) =>
      apiFetch("transfers", { method: "POST", idempotencyKey, body }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(tr.initiated);
      void queryClient.invalidateQueries({ queryKey: transfersResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const completeMutation = useMutation({
    mutationFn: idempotentMutation<
      string,
      { outbound_transaction_id: string | null; inbound_transaction_id: string | null }
    >((id, idempotencyKey) =>
      apiFetch<{
        outbound_transaction_id: string | null;
        inbound_transaction_id: string | null;
      }>(`transfers/${id}/complete`, { method: "POST", idempotencyKey, body: {} }),
    ),
    onSuccess: (response) => {
      setActionError(null);
      if (response.outbound_transaction_id && response.inbound_transaction_id) {
        setMessage(
          tr.completedTxn
            .replace("{outboundId}", response.outbound_transaction_id)
            .replace("{inboundId}", response.inbound_transaction_id),
        );
      } else {
        setMessage(tr.completed);
      }
      void queryClient.invalidateQueries({ queryKey: transfersResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const cancelMutation = useMutation({
    mutationFn: idempotentMutation<string, unknown>((id, idempotencyKey) =>
      apiFetch(`transfers/${id}/cancel`, { method: "POST", idempotencyKey, body: {} }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(tr.cancelled);
      void queryClient.invalidateQueries({ queryKey: transfersResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  function initiate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const initiatedAt = optionalIsoDateTime(form.get("initiated_at"));
    initiateMutation.mutate({
      item_id: String(form.get("item_id")),
      lot_id: String(form.get("lot_id")),
      source_bin_id: String(form.get("source_bin_id") || selectedBinId),
      destination_bin_id: String(form.get("destination_bin_id")),
      quantity: String(form.get("quantity")),
      quantity_uom: String(form.get("quantity_uom")),
      ...(initiatedAt ? { initiated_at: initiatedAt } : {}),
    });
  }

  const completeMutate = completeMutation.mutate;
  const cancelMutate = cancelMutation.mutate;
  const rowActionPending = completeMutation.isPending || cancelMutation.isPending;

  const renderCell = useCallback(
    (col: TableColumnDef, transfer: Transfer): ReactNode => {
      if (col.id === "product") {
        const item = itemById.get(transfer.item_id);
        return (
          <div className="space-y-0.5 min-w-0">
            <div className="font-medium text-ink text-pretty">
              {item?.name ?? transfer.item_id.slice(0, 8)}
            </div>
            <div className="text-xs text-ink-muted code">
              {transfer.transfer_id.slice(0, 8)}
              {item?.code ? ` · ${item.code}` : ""}
            </div>
          </div>
        );
      }
      if (col.id === "from") {
        const source = binById.get(transfer.source_bin_id);
        return (
          <span className="text-sm text-ink text-pretty" title={source?.label}>
            {source?.name ?? transfer.source_bin_id.slice(0, 8)}
          </span>
        );
      }
      if (col.id === "to") {
        const dest = binById.get(transfer.destination_bin_id);
        return (
          <span className="text-sm text-ink text-pretty" title={dest?.label}>
            {dest?.name ?? transfer.destination_bin_id.slice(0, 8)}
          </span>
        );
      }
      if (col.id === "quantity") {
        const qty = transfer.quantity?.trim();
        if (!qty) return <span className="text-ink-muted">—</span>;
        const hasEntered =
          transfer.entered_quantity &&
          transfer.entered_uom &&
          transfer.entered_uom !== transfer.quantity_uom;
        const isSplit =
          transfer.destination_lot_id != null && transfer.destination_lot_id !== transfer.lot_id;
        return (
          <div className="space-y-0.5">
            <span className="tabular-nums whitespace-nowrap block">
              <span className="font-medium text-ink">{formatTransferQty(qty, locale)}</span>
              {transfer.quantity_uom ? (
                <span className="text-ink-muted font-normal"> {transfer.quantity_uom}</span>
              ) : null}
            </span>
            {hasEntered ? (
              <span className="text-xs text-ink-muted tabular-nums block">
                {tr.enteredPreview
                  .replace(
                    "{qty}",
                    formatTransferQty(transfer.entered_quantity ?? "", locale),
                  )
                  .replace("{uom}", transfer.entered_uom ?? "")}
              </span>
            ) : null}
            {isSplit ? (
              <span className="inline-block rounded-sm border border-teal/50 bg-teal-soft/50 px-1.5 py-0.5 text-[10px] font-medium text-teal-deep">
                {tr.splitLotBadge}
              </span>
            ) : null}
          </div>
        );
      }
      if (col.id === "status") {
        return (
          <div className="space-y-1.5">
            <StatusToneChip
              label={tr.status[transfer.status] ?? transfer.status}
              tone={TRANSFER_STATUS_TONES[transfer.status] ?? "neutral"}
            />
            {transfer.status === "initiated" ? (
              <span className="flex flex-wrap gap-3">
                <button
                  type="button"
                  disabled={rowActionPending}
                  className="underline text-teal text-sm font-medium disabled:opacity-50"
                  onClick={() => completeMutate(transfer.transfer_id)}
                >
                  {tr.complete}
                </button>
                <button
                  type="button"
                  disabled={rowActionPending}
                  className="underline text-block text-sm font-medium disabled:opacity-50"
                  onClick={() => cancelMutate(transfer.transfer_id)}
                >
                  {c.cancel}
                </button>
              </span>
            ) : null}
          </div>
        );
      }
      if (col.id === "outbound") {
        const source = binById.get(transfer.source_bin_id);
        const place = source?.name ?? transfer.source_bin_id.slice(0, 8);
        return transfer.outbound_transaction_id ? (
          <Link
            href={`/ledger?txn=${encodeURIComponent(transfer.outbound_transaction_id)}`}
            className="underline text-teal text-sm text-pretty"
            aria-label={`${tr.legOutboundLink}: ${place}`}
            title={`${place} · ${transfer.outbound_transaction_id}`}
          >
            {place}
          </Link>
        ) : (
          <span className="text-sm text-pretty">
            <span className="text-ink">{place}</span>
            <span className="block text-xs text-ink-muted">{tr.legPending}</span>
          </span>
        );
      }
      if (col.id === "inbound") {
        const dest = binById.get(transfer.destination_bin_id);
        const place = dest?.name ?? transfer.destination_bin_id.slice(0, 8);
        return transfer.inbound_transaction_id ? (
          <Link
            href={`/ledger?txn=${encodeURIComponent(transfer.inbound_transaction_id)}`}
            className="underline text-teal text-sm text-pretty"
            aria-label={`${tr.legInboundLink}: ${place}`}
            title={`${place} · ${transfer.inbound_transaction_id}`}
          >
            {place}
          </Link>
        ) : (
          <span className="text-sm text-pretty">
            <span className="text-ink">{place}</span>
            <span className="block text-xs text-ink-muted">{tr.legPending}</span>
          </span>
        );
      }
      return null;
    },
    [
      binById,
      c.cancel,
      cancelMutate,
      completeMutate,
      itemById,
      locale,
      rowActionPending,
      tr.complete,
      tr.enteredPreview,
      tr.legInboundLink,
      tr.legOutboundLink,
      tr.legPending,
      tr.splitLotBadge,
      tr.status,
    ],
  );

  if (!settings.transfers_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.transfersModuleDisabled} />
      </div>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={tr.title} helpSlug="transfers" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{tr.subtitle}</p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <form key={`${seed.item}-${seed.sourceSite}-${seed.destSite}-${items.length}-${bins.length}`} onSubmit={initiate} className="grid sm:grid-cols-2 gap-4 vp-panel">
        <FormField label={c.item} description={c.itemHelp}>
          <Select name="item_id" required defaultValue={seed.item} className="w-full border border-line px-2.5 py-2">
            <option value="">{c.item}</option>
            {items.map((i) => (
              <option key={i.id} value={i.id}>{i.name}</option>
            ))}
          </Select>
        </FormField>
        <FormField label={tr.lotIdPlaceholder} description={tr.lotIdHelp}>
          <input name="lot_id" required placeholder={tr.lotIdPlaceholder} className="w-full border border-line px-2.5 py-2 code text-xs" />
        </FormField>
        <FormField label={tr.sourceBin} description={tr.sourceBinHelp}>
          <Select name="source_bin_id" defaultValue={seedSource} className="w-full border border-line px-2.5 py-2">
            <option value="">{tr.sourceBin}</option>
            {bins.map((b) => (
              <option key={b.id} value={b.id}>{b.label}</option>
            ))}
          </Select>
        </FormField>
        <FormField label={tr.destinationBin} description={tr.destinationBinHelp}>
          <Select name="destination_bin_id" required defaultValue={seedDestination} className="w-full border border-line px-2.5 py-2">
            <option value="">{tr.destinationBin}</option>
            {bins.map((b) => (
              <option key={b.id} value={b.id}>{b.label}</option>
            ))}
          </Select>
        </FormField>
        <FormField label={c.quantity} description={c.quantityHelp}>
          <input name="quantity" required placeholder={c.quantity} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={c.uom} description={c.uomHelp}>
          <input name="quantity_uom" required placeholder={c.uom} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={tr.initiatedAt} description={tr.initiatedAtHelp}>
          <input name="initiated_at" type="datetime-local" className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <button
          type="submit"
          disabled={initiateMutation.isPending}
          className="vp-btn-primary sm:col-span-2 py-2 disabled:opacity-50"
        >
          {tr.initiate}
        </button>
      </form>

      <PrefsTablePanel
        title={tr.listHeading}
        prefs={prefs}
        prefsLabels={t.tablePrefs}
        showPrefs={transfers.length > 0}
        refresh={{
          label: c.refresh,
          busyLabel: c.refreshing,
          busy: loading,
          onClick: () => void transfersQuery.refetch(),
        }}
      >
        <PrefsTable
          prefs={prefs}
          rows={paging.pageRows}
          getRowKey={(row) => row.transfer_id}
          renderCell={renderCell}
          cellClassName={(col) => {
            if (col.id === "quantity") return "tabular-nums whitespace-nowrap align-top";
            if (col.id === "status") return "align-top whitespace-nowrap";
            if (col.id === "outbound" || col.id === "inbound") {
              return "align-top min-w-[8rem]";
            }
            if (col.id === "product" || col.id === "from" || col.id === "to") {
              return "align-top min-w-[7rem]";
            }
            return "align-top";
          }}
          loading={loading && transfers.length === 0}
          loadingLabel={<p className="text-sm text-ink-muted">{c.refreshing}</p>}
          empty={
            <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">{tr.empty}</p>
          }
          pagination={{
            labels: t.tablePagination,
            pageIndex: paging.pageIndex,
            pageCount: paging.pageCount,
            total: paging.total,
            pageSize: paging.pageSize,
            onPageChange: paging.setPageIndex,
          }}
        />
      </PrefsTablePanel>
    </div>
  );
}
