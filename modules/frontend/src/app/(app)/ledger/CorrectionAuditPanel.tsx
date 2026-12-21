"use client";

import { useCallback, useMemo, type ReactNode } from "react";
import { createQueryKeys } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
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
import {
  correctionAuditFieldTone,
  mergeCorrectionAuditFieldTones,
} from "@/lib/correctionAuditFieldTones";
import { formatDateTime } from "@/lib/formatDate";

type CorrectionAuditHit = {
  kind: string;
  correction_id: string;
  subject_id: string;
  subject_label: string;
  reason: string | null;
  fields_changed: string[];
  created_at: string;
  actor_user_id: string | null;
  actor_email: string | null;
  actor_display_name: string | null;
};

const KIND_LABEL_KEY = {
  ledger_movement: "auditKindLedger",
  purchase_order: "auditKindPurchaseOrder",
  purchase_order_line: "auditKindPurchaseOrderLine",
  stock_transfer: "auditKindTransfer",
} as const;

type KindKey = keyof typeof KIND_LABEL_KEY;

export default function CorrectionAuditPanel() {
  const t = useMessages();
  const { locale } = useLocale();
  const { auth, settings } = useSelectedBin();
  const lg = t.ledger;
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const auditQuery = useQuery({
    queryKey: keys.resource("ledger-correction-audits").list(),
    queryFn: async () => {
      const data = await apiFetch<{ items: CorrectionAuditHit[] }>("ledger/correction-audits", {
        searchParams: { limit: "100" },
      });
      return data.items ?? [];
    },
  });
  const items = useMemo(() => auditQuery.data ?? [], [auditQuery.data]);
  const loading = auditQuery.isPending;
  const error = auditQuery.error ? formatApiError(auditQuery.error) : null;
  const fieldTones = useMemo(
    () => mergeCorrectionAuditFieldTones(settings.correction_audit_field_tones),
    [settings.correction_audit_field_tones],
  );

  const kindLabel = useCallback(
    (kind: string): string => {
      if (kind in KIND_LABEL_KEY) {
        return lg[KIND_LABEL_KEY[kind as KindKey]];
      }
      return kind;
    },
    [lg],
  );

  const fieldLabel = useCallback(
    (field: string): string => lg.auditFields[field] ?? field,
    [lg.auditFields],
  );

  const formatFields = useCallback(
    (fields: string[]): string =>
      fields.length > 0 ? fields.map(fieldLabel).join(", ") : lg.auditFieldsNone,
    [fieldLabel, lg.auditFieldsNone],
  );

  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "when", label: lg.auditColWhen, defaultOrder: 0 },
      { id: "kind", label: lg.auditColKind, defaultOrder: 1 },
      { id: "subject", label: lg.auditColSubject, defaultOrder: 2 },
      { id: "fields", label: lg.auditColFields, defaultOrder: 3 },
      { id: "reason", label: lg.auditColReason, defaultOrder: 4 },
      { id: "actor", label: lg.auditColActor, defaultOrder: 5 },
    ],
    [lg.auditColActor, lg.auditColFields, lg.auditColKind, lg.auditColReason, lg.auditColSubject, lg.auditColWhen],
  );

  const prefs = useTablePrefs("ledger.correctionAudits", columns, {
    userId: auth.user_id,
  });

  const sorted = useMemo(
    () =>
      prefs.sortRows(items, (row, columnId) => {
        switch (columnId) {
          case "when":
            return row.created_at;
          case "kind":
            return kindLabel(row.kind);
          case "subject":
            return row.subject_label;
          case "fields":
            return formatFields(row.fields_changed);
          case "reason":
            return row.reason ?? "";
          case "actor":
            return row.actor_display_name || row.actor_email || "";
          default:
            return "";
        }
      }),
    [formatFields, items, kindLabel, prefs.sort, prefs.sortRows],
  );

  const paging = usePagedList(sorted, prefs.pageSize);

  const renderCell = useCallback(
    (col: TableColumnDef, row: CorrectionAuditHit): ReactNode => {
      if (col.id === "when") {
        return (
          <span className="whitespace-nowrap tabular-nums text-ink">
            {formatDateTime(row.created_at, locale)}
          </span>
        );
      }
      if (col.id === "kind") {
        return <span className="whitespace-nowrap text-ink">{kindLabel(row.kind)}</span>;
      }
      if (col.id === "subject") {
        return (
          <>
            <p className="font-medium text-ink break-words">{row.subject_label}</p>
            <p className="code text-xs text-ink-muted" title={row.subject_id}>
              {row.subject_id.slice(0, 8)}…
            </p>
          </>
        );
      }
      if (col.id === "fields") {
        if (row.fields_changed.length === 0) {
          return <span className="text-ink-muted">{lg.auditFieldsNone}</span>;
        }
        return (
          <div className="flex flex-wrap gap-1.5">
            {row.fields_changed.map((field) => (
              <StatusToneChip
                key={field}
                label={fieldLabel(field)}
                tone={correctionAuditFieldTone(field, fieldTones)}
              />
            ))}
          </div>
        );
      }
      if (col.id === "reason") {
        return row.reason ? (
          <p className="text-pretty leading-snug text-ink">{row.reason}</p>
        ) : (
          <span className="text-ink-muted">{lg.auditReasonNone}</span>
        );
      }
      if (col.id === "actor") {
        const actorName = row.actor_display_name || row.actor_email || lg.unknownActor;
        return (
          <>
            <p className="text-ink break-words">{actorName}</p>
            {row.actor_display_name && row.actor_email ? (
              <p className="text-xs text-ink-muted break-all">{row.actor_email}</p>
            ) : null}
          </>
        );
      }
      return null;
    },
    [fieldLabel, fieldTones, kindLabel, lg.auditFieldsNone, lg.auditReasonNone, lg.unknownActor, locale],
  );

  return (
    <PrefsTablePanel
      title={lg.auditFormTitle}
      description={lg.auditFormHint}
      prefs={prefs}
      prefsLabels={t.tablePrefs}
      showPrefs={items.length > 0}
      refresh={{
        label: t.common.refresh,
        busyLabel: t.common.refreshing,
        busy: loading || auditQuery.isFetching,
        onClick: () => void auditQuery.refetch(),
      }}
    >
      <PrefsTable
        prefs={prefs}
        rows={paging.pageRows}
        getRowKey={(row) => `${row.kind}:${row.correction_id}`}
        renderCell={renderCell}
        cellClassName={(col) => {
          if (col.id === "when" || col.id === "kind") return "whitespace-nowrap text-ink";
          if (col.id === "reason") return "max-w-xs";
          return undefined;
        }}
        before={error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
        loading={loading}
        loadingLabel={<p className="text-sm text-ink-muted">{lg.auditLoading}</p>}
        empty={
          !error ? (
            <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
              {lg.auditEmpty}
            </p>
          ) : null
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
  );
}
