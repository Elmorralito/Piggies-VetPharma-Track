"use client";

import { FormEvent, Fragment, useEffect, useId, useMemo, useRef, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FeedbackFlash } from "@/components/FeedbackFlash";
import { FormField } from "@/components/FormField";
import { LocaleNameAddOns } from "@/components/LocaleNameAddOns";
import { ModuleTitle } from "@/components/ModuleTitle";
import { NodeActions } from "@/components/NodeActions";
import {
  TablePagination,
  TablePrefsControl,
  TableSortHeader,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { LOCALE_LABELS, type Locale } from "@/i18n/locales";
import { hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import {
  formatLocaleNameSummary,
  joinLocaleNames,
  splitLocaleNames,
  type LocaleNameRow,
} from "@/lib/localeNameOverrides";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";

type FormFeedback = { tone: "ok" | "exists"; text: string };
type BusyKind = "create" | "save" | "toggle" | null;

export default function AdminProductionStagesPage() {
  const { auth, settings } = useSelectedBin();
  const t = useMessages();
  const a = t.admin;
  const { locale } = useLocale();
  const appliesId = useId();
  const createLocaleBlockId = useId();
  const editLocaleBlockId = useId();
  const listHeadingId = useId();
  const mutateLock = useRef(false);
  const reloadAbort = useRef<AbortController | null>(null);
  const [stages, setStages] = useState<ProductionStage[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [feedback, setFeedback] = useState<FormFeedback | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [createLocaleRows, setCreateLocaleRows] = useState<LocaleNameRow[]>([]);
  const [editLocaleRows, setEditLocaleRows] = useState<LocaleNameRow[]>([]);
  const [busy, setBusy] = useState<BusyKind>(null);
  const [busyStageId, setBusyStageId] = useState<string | null>(null);
  const [listLoading, setListLoading] = useState(true);

  const tenantDefaultLocale = settings.default_locale as Locale;
  const defaultNameHelp = a.localeDefaultNameHelp.replace("{language}", LOCALE_LABELS[tenantDefaultLocale]);

  const stageColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "name", label: t.common.name, defaultOrder: 0 },
      { id: "code", label: t.common.code, defaultOrder: 1 },
      { id: "scope", label: a.productionStageScopeColumn, defaultOrder: 2 },
      { id: "status", label: t.common.status, defaultOrder: 3 },
      { id: "actions", label: "", pinned: "last", sortable: false },
    ],
    [a.productionStageScopeColumn, t.common.code, t.common.name, t.common.status],
  );
  const stagePrefs = useTablePrefs("admin.productionStages", stageColumns, {
    userId: auth.user_id,
  });
  const sortStageRows = stagePrefs.sortRows;
  const sortedStages = useMemo(
    () =>
      sortStageRows(stages, (stage, columnId) => {
        switch (columnId) {
          case "name":
            return stageLabel(stage, locale);
          case "code":
            return stage.code;
          case "scope":
            return stage.applies_to_all ? 0 : 1;
          case "status":
            return stage.is_active ? 0 : 1;
          default:
            return "";
        }
      }),
    [locale, sortStageRows, stages],
  );
  const stagePaging = usePagedList(sortedStages, stagePrefs.pageSize);

  async function reload() {
    reloadAbort.current?.abort();
    const controller = new AbortController();
    reloadAbort.current = controller;
    const data = await apiFetch<{ items: ProductionStage[] }>("admin/production-stages", {
      signal: controller.signal,
    });
    if (controller.signal.aborted) return;
    setStages(data.items ?? []);
  }

  useEffect(() => {
    if (!hasTenantAdmin(auth)) {
      setListLoading(false);
      return;
    }
    let cancelled = false;
    setListLoading(true);
    void reload()
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(formatApiError(err));
      })
      .finally(() => {
        if (!cancelled) setListLoading(false);
      });
    return () => {
      cancelled = true;
      reloadAbort.current?.abort();
    };
    // auth identity is the gate; reload closes over the latest abort ref.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [auth]);

  if (!hasTenantAdmin(auth)) {
    return (
      <div className="max-w-xl min-w-0">
        <ErrorPanel title={a.accessDeniedTitle} guidance={a.accessDeniedGuidance} />
      </div>
    );
  }

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutateLock.current || busy) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const code = String(data.get("code") || "").trim();
    const name = String(data.get("name") || "").trim();
    const stored = joinLocaleNames(name, createLocaleRows, tenantDefaultLocale);
    const description = String(data.get("description") || "").trim();
    if (!name) return;

    mutateLock.current = true;
    setBusy("create");
    setError(null);
    setFeedback(null);
    try {
      await apiFetch("admin/production-stages", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          code,
          name: stored.name,
          name_es: stored.name_es,
          description: description || null,
          applies_to_all: data.get("applies_to_all") === "on",
        },
      });
      form.reset();
      setCreateLocaleRows([]);
      setFeedback({ tone: "ok", text: a.productionStageCreated });
      await reload();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_PRODUCTION_STAGE") {
        setFeedback({ tone: "exists", text: a.productionStageExists });
        return;
      }
      setError(formatApiError(err));
    } finally {
      mutateLock.current = false;
      setBusy(null);
    }
  }

  async function patch(
    stage: ProductionStage,
    body: Record<string, unknown>,
    message: string,
    kind: Exclude<BusyKind, "create" | null>,
  ): Promise<boolean> {
    if (mutateLock.current || busy) return false;
    mutateLock.current = true;
    setBusy(kind);
    setBusyStageId(stage.id);
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`admin/production-stages/${stage.id}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      setFeedback({ tone: "ok", text: message });
      await reload();
      return true;
    } catch (err) {
      setError(formatApiError(err));
      return false;
    } finally {
      mutateLock.current = false;
      setBusy(null);
      setBusyStageId(null);
    }
  }

  function startEdit(stage: ProductionStage) {
    if (busy) return;
    setEditingId(stage.id);
    const split = splitLocaleNames(stage, tenantDefaultLocale);
    setEditName(split.primary);
    setEditDescription(stage.description ?? "");
    setEditLocaleRows(split.rows);
    setFeedback(null);
    setError(null);
  }

  function cancelEdit() {
    if (busy) return;
    setEditingId(null);
    setEditName("");
    setEditDescription("");
    setEditLocaleRows([]);
  }

  async function saveLabels(stage: ProductionStage) {
    const name = editName.trim();
    if (!name) {
      setError({
        title: t.errors.invalidProductionStage,
        guidance: defaultNameHelp,
      });
      return;
    }
    const stored = joinLocaleNames(name, editLocaleRows, tenantDefaultLocale);
    const ok = await patch(
      stage,
      {
        name: stored.name,
        name_es: stored.name_es,
        description: editDescription.trim() || null,
      },
      a.productionStageUpdated,
      "save",
    );
    if (ok) {
      setEditingId(null);
      setEditLocaleRows([]);
    }
  }

  const locked = busy !== null;

  return (
    <div className="space-y-6 sm:space-y-8 w-full min-w-0 max-w-4xl">
      <header className="min-w-0 space-y-1.5">
        <ModuleTitle title={a.productionStagesTitle} helpSlug="admin" />
        <p className="text-ink-muted text-pretty leading-relaxed max-w-prose break-words">
          {a.productionStagesSubtitle}
        </p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {feedback ? (
        <FeedbackFlash
          tone={feedback.tone}
          text={feedback.text}
          className={
            feedback.tone === "ok"
              ? "vp-success text-sm font-medium break-words"
              : "text-sm text-block break-words"
          }
        />
      ) : null}
      <form
        onSubmit={(event) => void onCreate(event)}
        className="grid gap-4 vp-panel min-w-0 sm:grid-cols-2"
        aria-busy={busy === "create" || undefined}
      >
        <FormField label={a.productionStageCode} description={a.productionStageCodeHelp}>
          <input
            name="code"
            maxLength={32}
            disabled={locked}
            autoComplete="off"
            spellCheck={false}
            placeholder={t.common.codeOptional}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          />
        </FormField>
        <FormField label={a.productionStageName} description={defaultNameHelp}>
          <input
            name="name"
            required
            maxLength={128}
            pattern=".*\S.*"
            disabled={locked}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          />
        </FormField>
        <LocaleNameAddOns
          rows={createLocaleRows}
          onChange={setCreateLocaleRows}
          blockId={createLocaleBlockId}
          locked={locked}
          tenantDefaultLocale={tenantDefaultLocale}
        />
        <FormField
          label={a.productionStageDescription}
          description={a.productionStageDescriptionHelp}
          className="sm:col-span-2"
        >
          <textarea
            name="description"
            rows={3}
            maxLength={512}
            disabled={locked}
            className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
          />
        </FormField>
        <FormField
          label={a.productionStageAppliesToAll}
          description={a.productionStageAppliesToAllHelp}
          controlId={appliesId}
          className="sm:self-end"
        >
          <span className="inline-flex min-h-11 items-center">
            <input
              id={appliesId}
              name="applies_to_all"
              type="checkbox"
              disabled={locked}
              className="h-5 w-5 accent-[var(--teal)]"
            />
          </span>
        </FormField>
        <button
          type="submit"
          disabled={locked}
          aria-busy={busy === "create" || undefined}
          className="vp-btn-primary px-3 py-2.5 sm:col-span-2 w-full sm:w-fit min-h-11 disabled:opacity-60"
        >
          {busy === "create" ? t.common.saving : a.productionStageCreate}
        </button>
      </form>
      <section
        className="vp-panel space-y-4 min-w-0"
        aria-busy={listLoading || undefined}
        aria-labelledby={listHeadingId}
      >
        <div className="space-y-1">
          <div className="flex items-baseline justify-between gap-3">
            <h3 id={listHeadingId} className="font-semibold tracking-tight text-balance">
              {a.productionStagesHeading}
            </h3>
            {stages.length > 0 ? (
              <TablePrefsControl prefs={stagePrefs} labels={t.tablePrefs} />
            ) : null}
          </div>
          <p className="text-xs text-ink-muted text-pretty leading-relaxed max-w-prose">
            {a.productionStageCodeImmutableHelp}
          </p>
        </div>
        {listLoading ? (
          <p className="text-sm text-ink-muted" role="status">
            {t.common.loading}
          </p>
        ) : null}
        {!listLoading && stages.length === 0 ? (
          <p className="text-sm text-ink-muted">{a.productionStagesEmpty}</p>
        ) : null}
        {stages.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm vp-list [content-visibility:auto]">
                <thead className="text-left text-ink-muted">
                  <tr>
                    {stagePrefs.visibleColumns.map((col) => (
                      <th
                        key={col.id}
                        className={`px-3 py-2 ${col.pinned === "last" ? "text-right" : ""}`}
                      >
                        {col.pinned === "last" ? null : (
                          <TableSortHeader
                            label={col.label}
                            columnId={col.id}
                            sort={stagePrefs.sort}
                            sortable={col.sortable !== false}
                            onCycle={stagePrefs.cycleSort}
                          />
                        )}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {stagePaging.pageRows.map((stage) => {
                    const rowBusy = locked && busyStageId === stage.id;
                    const editing = editingId === stage.id;
                    const colSpan = stagePrefs.visibleColumns.length;
                    const localeSummary = formatLocaleNameSummary(stage, tenantDefaultLocale);
                    return (
                      <Fragment key={stage.id}>
                        <tr className="border-t border-line align-top">
                          {stagePrefs.visibleColumns.map((col) => {
                            if (col.id === "name") {
                              return (
                                <td key={col.id} className="px-3 py-2 min-w-[12rem]">
                                  <p className="font-medium text-ink flex flex-wrap items-center gap-2">
                                    <span className="break-words">{stageLabel(stage, locale)}</span>
                                    {!stage.is_active ? (
                                      <span className="text-xs font-semibold uppercase tracking-wide text-block">
                                        {t.common.inactive}
                                      </span>
                                    ) : null}
                                  </p>
                                  {localeSummary ? (
                                    <p className="mt-0.5 text-xs text-ink-muted break-words">
                                      {localeSummary}
                                    </p>
                                  ) : null}
                                  {stage.description ? (
                                    <p className="mt-0.5 text-xs text-ink-muted text-pretty break-words max-w-prose">
                                      {stage.description}
                                    </p>
                                  ) : null}
                                </td>
                              );
                            }
                            if (col.id === "code") {
                              return (
                                <td key={col.id} className="px-3 py-2">
                                  <span className="code text-xs text-ink-muted">{stage.code}</span>
                                </td>
                              );
                            }
                            if (col.id === "scope") {
                              return (
                                <td key={col.id} className="px-3 py-2 text-ink-muted">
                                  {stage.applies_to_all
                                    ? a.productionStageScopeAll
                                    : a.productionStageScopeTagged}
                                </td>
                              );
                            }
                            if (col.id === "status") {
                              return (
                                <td key={col.id} className="px-3 py-2 text-xs text-ink-muted">
                                  {stage.is_active ? t.common.active : t.common.inactive}
                                </td>
                              );
                            }
                            if (col.id !== "actions") {
                              return <td key={col.id} className="px-3 py-2" />;
                            }
                            return (
                              <td key={col.id} className="px-3 py-2">
                                <NodeActions
                                  busy={locked}
                                  isActive={stage.is_active}
                                  editing={editing}
                                  editLabel={a.productionStageEditLabels}
                                  deactivateLabel={a.productionStageDeactivate}
                                  activateLabel={a.productionStageActivate}
                                  activeLabel={t.common.active}
                                  inactiveLabel={t.common.inactive}
                                  onEdit={() => (editing ? cancelEdit() : startEdit(stage))}
                                  onDeactivate={() =>
                                    void patch(
                                      stage,
                                      { is_active: false },
                                      a.productionStageUpdated,
                                      "toggle",
                                    )
                                  }
                                  onActivate={() =>
                                    void patch(
                                      stage,
                                      { is_active: true },
                                      a.productionStageUpdated,
                                      "toggle",
                                    )
                                  }
                                />
                              </td>
                            );
                          })}
                        </tr>
                        {editing ? (
                          <tr className="border-t border-line bg-surface-raised/40">
                            <td colSpan={colSpan} className="px-3 py-3">
                              <div className="grid gap-3 rounded border border-line/90 bg-surface-raised/60 p-3.5 min-w-0 sm:grid-cols-2">
                                <FormField label={a.productionStageName} description={defaultNameHelp}>
                                  <input
                                    value={editName}
                                    onChange={(event) => setEditName(event.target.value)}
                                    required
                                    maxLength={128}
                                    disabled={locked}
                                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                  />
                                </FormField>
                                <LocaleNameAddOns
                                  rows={editLocaleRows}
                                  onChange={setEditLocaleRows}
                                  blockId={editLocaleBlockId}
                                  locked={locked}
                                  tenantDefaultLocale={tenantDefaultLocale}
                                />
                                <FormField
                                  label={a.productionStageDescription}
                                  description={a.productionStageDescriptionHelp}
                                  className="sm:col-span-2"
                                >
                                  <textarea
                                    value={editDescription}
                                    onChange={(event) => setEditDescription(event.target.value)}
                                    rows={3}
                                    maxLength={512}
                                    disabled={locked}
                                    className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
                                  />
                                </FormField>
                                <div className="flex flex-wrap gap-2 sm:col-span-2">
                                  <button
                                    type="button"
                                    disabled={locked || !editName.trim()}
                                    aria-busy={(rowBusy && busy === "save") || undefined}
                                    className="vp-btn-primary px-3 py-2.5 w-full sm:w-fit min-h-11 disabled:opacity-60"
                                    onClick={() => void saveLabels(stage)}
                                  >
                                    {rowBusy && busy === "save"
                                      ? t.common.saving
                                      : a.productionStageSaveLabels}
                                  </button>
                                  <button
                                    type="button"
                                    disabled={locked}
                                    className="inline-flex items-center justify-center text-sm min-h-11 px-3 rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70 active:bg-teal-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-50 w-full sm:w-auto"
                                    onClick={cancelEdit}
                                  >
                                    {t.common.cancel}
                                  </button>
                                </div>
                              </div>
                            </td>
                          </tr>
                        ) : null}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <TablePagination
              labels={t.tablePagination}
              pageIndex={stagePaging.pageIndex}
              pageCount={stagePaging.pageCount}
              total={stagePaging.total}
              pageSize={stagePaging.pageSize}
              onPageChange={stagePaging.setPageIndex}
            />
          </>
        ) : null}
      </section>
    </div>
  );
}
