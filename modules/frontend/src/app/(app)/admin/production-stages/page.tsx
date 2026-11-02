"use client";

import { FormEvent, useEffect, useId, useRef, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { LocaleNameAddOns } from "@/components/LocaleNameAddOns";
import { ModuleTitle } from "@/components/ModuleTitle";
import { NodeActions } from "@/components/NodeActions";
import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import type { Locale } from "@/i18n/locales";
import { hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import {
  localeNameRowsFromRecord,
  overrideFromLocaleNameRows,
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
    const nameEs = overrideFromLocaleNameRows(createLocaleRows, "es_LATAM");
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
          name,
          name_es: nameEs || null,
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
    setEditName(stage.name);
    setEditDescription(stage.description ?? "");
    setEditLocaleRows(localeNameRowsFromRecord(stage));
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
        guidance: a.productionStageNameHelp,
      });
      return;
    }
    const nameEs = overrideFromLocaleNameRows(editLocaleRows, "es_LATAM");
    const ok = await patch(
      stage,
      {
        name,
        name_es: nameEs || null,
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
        <p
          role="status"
          className={
            feedback.tone === "ok"
              ? "vp-success text-sm font-medium break-words"
              : "text-sm text-block break-words"
          }
        >
          {feedback.text}
        </p>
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
        <FormField label={a.productionStageName} description={a.productionStageNameHelp}>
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
        className="vp-list p-4 space-y-4 min-w-0"
        aria-busy={listLoading || undefined}
      >
        <h2 className="font-medium tracking-tight">{a.productionStagesHeading}</h2>
        <p className="text-xs text-ink-muted text-pretty leading-relaxed max-w-prose">
          {a.productionStageCodeImmutableHelp}
        </p>
        {listLoading ? (
          <p className="text-sm text-ink-muted" role="status">
            {t.common.loading}
          </p>
        ) : null}
        {!listLoading && stages.length === 0 ? (
          <p className="text-sm text-ink-muted">{a.productionStagesEmpty}</p>
        ) : null}
        <ul className="space-y-3 text-sm min-w-0 divide-y divide-line/60">
          {stages.map((stage) => {
            const rowBusy = locked && busyStageId === stage.id;
            const editing = editingId === stage.id;
            return (
              <li key={stage.id} className="space-y-2 min-w-0 pt-3 first:pt-0">
                <div className="flex gap-3 justify-between items-start">
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-medium break-words text-ink">
                      {stageLabel(stage, locale)}
                    </p>
                    <p className="text-xs text-ink-muted break-words">
                      <span className="code">{stage.code}</span>
                      {stage.applies_to_all ? ` · ${a.productionStageAppliesToAll}` : ""}
                    </p>
                    {stage.name_es ? (
                      <p className="text-xs text-ink-muted break-words">
                        en: {stage.name} · es: {stage.name_es}
                      </p>
                    ) : null}
                    {stage.description ? (
                      <p className="text-xs text-ink-muted text-pretty break-words max-w-prose">
                        {stage.description}
                      </p>
                    ) : null}
                  </div>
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
                </div>
                {editing ? (
                  <div className="grid gap-3 border-t border-line/70 pt-3 min-w-0 sm:grid-cols-2">
                    <FormField label={a.productionStageName} description={a.productionStageNameHelp}>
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
                ) : null}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
