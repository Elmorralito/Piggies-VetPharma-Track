"use client";

import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Select } from "@/components/Select";
import { FormEvent, useId, useMemo, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FeedbackFlash } from "@/components/FeedbackFlash";
import { FormField } from "@/components/FormField";
import { LocaleNameAddOns } from "@/components/LocaleNameAddOns";
import { ModuleTitle } from "@/components/ModuleTitle";
import { NodeActions } from "@/components/NodeActions";
import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { LOCALE_LABELS, type Locale } from "@/i18n/locales";
import { hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import {
  formatLocaleNameSummary,
  joinLocaleNames,
  splitLocaleNames,
  type LocaleNameRow,
} from "@/lib/localeNameOverrides";
import type { ApiSchema } from "@/lib/types";
import { uomDisplayName } from "@/lib/uomLabel";

type UomType = Omit<ApiSchema<"UomTypeResponse">, "name_es"> & {
  name_es: string | null;
};
type UomUnit = Omit<ApiSchema<"UomUnitResponse">, "name_es"> & {
  name_es: string | null;
};
type FormFeedback = { tone: "ok" | "exists"; text: string };
type EditTarget =
  | { kind: "type"; id: string }
  | { kind: "unit"; id: string }
  | null;

export default function AdminUomPage() {
  const { auth, settings } = useSelectedBin();
  const t = useMessages();
  const a = t.admin;
  const { locale } = useLocale();
  const queryClient = useQueryClient();
  const isAdmin = hasTenantAdmin(auth);
  const uomQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource("admin-uom")
        .list({ include_inactive: "true" }),
    [auth.tenant_id, auth.user_id],
  );
  const createTypeLocaleId = useId();
  const createUnitLocaleId = useId();
  const editLocaleBlockId = useId();
  const [mutationError, setMutationError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [typeFeedback, setTypeFeedback] = useState<FormFeedback | null>(null);
  const [unitFeedback, setUnitFeedback] = useState<FormFeedback | null>(null);
  const [createTypeLocaleRows, setCreateTypeLocaleRows] = useState<LocaleNameRow[]>([]);
  const [createUnitLocaleRows, setCreateUnitLocaleRows] = useState<LocaleNameRow[]>([]);
  const [editing, setEditing] = useState<EditTarget>(null);
  const [editName, setEditName] = useState("");
  const [editLocaleRows, setEditLocaleRows] = useState<LocaleNameRow[]>([]);

  const tenantDefaultLocale = settings.default_locale as Locale;
  const defaultNameHelp = a.localeDefaultNameHelp.replace("{language}", LOCALE_LABELS[tenantDefaultLocale]);

  const uomQuery = useQuery({
    queryKey: uomQueryKey,
    enabled: isAdmin,
    queryFn: async () => {
      const data = await apiFetch<{ types: UomType[]; units: UomUnit[] }>("admin/uom", {
        searchParams: { include_inactive: "true" },
      });
      return {
        types: (data.types ?? []).map((item) => ({
          ...item,
          name_es: item.name_es ?? null,
        })),
        units: (data.units ?? []).map((item) => ({
          ...item,
          name_es: item.name_es ?? null,
        })),
      };
    },
  });

  const createTypeMutation = useMutation({
    mutationFn: idempotentMutation(
      async (body: Record<string, unknown>, idempotencyKey: string) => {
        await apiFetch("admin/uom/types", {
          method: "POST",
          idempotencyKey,
          body,
        });
      },
    ),
    onSuccess: async () => {
      setCreateTypeLocaleRows([]);
      setTypeFeedback({ tone: "ok", text: a.uomTypeCreated });
      await queryClient.invalidateQueries({ queryKey: uomQueryKey });
    },
    onError: (err) => {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_UOM_CODE") {
        setTypeFeedback({ tone: "exists", text: a.uomTypeExists });
        return;
      }
      setMutationError(formatApiError(err));
    },
  });

  const createUnitMutation = useMutation({
    mutationFn: idempotentMutation(
      async (body: Record<string, unknown>, idempotencyKey: string) => {
        await apiFetch("admin/uom/units", {
          method: "POST",
          idempotencyKey,
          body,
        });
      },
    ),
    onSuccess: async () => {
      setCreateUnitLocaleRows([]);
      setUnitFeedback({ tone: "ok", text: a.uomUnitCreated });
      await queryClient.invalidateQueries({ queryKey: uomQueryKey });
    },
    onError: (err) => {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_UOM_CODE") {
        setUnitFeedback({ tone: "exists", text: a.uomUnitExists });
        return;
      }
      setMutationError(formatApiError(err));
    },
  });

  const seedDefaultsMutation = useMutation({
    mutationFn: idempotentMutation(async (_vars: void, idempotencyKey: string) => {
      await apiFetch("admin/uom/seed-defaults", {
        method: "POST",
        idempotencyKey,
        body: {},
      });
    }),
    onSuccess: async () => {
      setMessage(a.uomSeeded);
      await queryClient.invalidateQueries({ queryKey: uomQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
    },
  });

  const patchMutation = useMutation({
    mutationFn: idempotentMutation(
      async (vars: { path: string; body: Record<string, unknown> }, idempotencyKey: string) => {
        await apiFetch(vars.path, {
          method: "PATCH",
          idempotencyKey,
          body: vars.body,
        });
      },
    ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: uomQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
    },
  });

  if (!isAdmin) {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={a.accessDeniedTitle} guidance={a.accessDeniedGuidance} />
      </div>
    );
  }

  const types = uomQuery.data?.types ?? [];
  const units = uomQuery.data?.units ?? [];
  const error = mutationError ?? (uomQuery.error ? formatApiError(uomQuery.error) : null);
  const mutating =
    createTypeMutation.isPending ||
    createUnitMutation.isPending ||
    seedDefaultsMutation.isPending ||
    patchMutation.isPending;

  async function createType(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMutationError(null);
    setMessage(null);
    setTypeFeedback(null);
    setUnitFeedback(null);
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await createTypeMutation.mutateAsync({
        code: String(data.get("code")),
        ...joinLocaleNames(String(data.get("name")), createTypeLocaleRows, tenantDefaultLocale),
      });
      form.reset();
    } catch {
      // Handled in createTypeMutation.onError
    }
  }

  async function createUnit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMutationError(null);
    setMessage(null);
    setTypeFeedback(null);
    setUnitFeedback(null);
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await createUnitMutation.mutateAsync({
        type_id: String(data.get("type_id")),
        code: String(data.get("code")),
        ...joinLocaleNames(String(data.get("name")), createUnitLocaleRows, tenantDefaultLocale),
      });
      form.reset();
    } catch {
      // Handled in createUnitMutation.onError
    }
  }

  async function seedDefaults() {
    setMutationError(null);
    setMessage(null);
    setTypeFeedback(null);
    setUnitFeedback(null);
    await seedDefaultsMutation.mutateAsync(undefined).catch(() => undefined);
  }

  async function setTypeActive(type: UomType, isActive: boolean) {
    setMutationError(null);
    setMessage(null);
    await patchMutation
      .mutateAsync({ path: `admin/uom/types/${type.id}`, body: { is_active: isActive } })
      .catch(() => undefined);
  }

  async function setUnitActive(unit: UomUnit, isActive: boolean) {
    setMutationError(null);
    setMessage(null);
    await patchMutation
      .mutateAsync({ path: `admin/uom/units/${unit.id}`, body: { is_active: isActive } })
      .catch(() => undefined);
  }

  function startEditType(type: UomType) {
    setEditing({ kind: "type", id: type.id });
    const split = splitLocaleNames(type, tenantDefaultLocale);
    setEditName(split.primary);
    setEditLocaleRows(split.rows);
    setMutationError(null);
    setMessage(null);
  }

  function startEditUnit(unit: UomUnit) {
    setEditing({ kind: "unit", id: unit.id });
    const split = splitLocaleNames(unit, tenantDefaultLocale);
    setEditName(split.primary);
    setEditLocaleRows(split.rows);
    setMutationError(null);
    setMessage(null);
  }

  function cancelEdit() {
    setEditing(null);
    setEditName("");
    setEditLocaleRows([]);
  }

  async function saveLabels() {
    const name = editName.trim();
    if (!editing || !name) return;
    setMutationError(null);
    setMessage(null);
    const kind = editing.kind;
    const path =
      kind === "type"
        ? `admin/uom/types/${editing.id}`
        : `admin/uom/units/${editing.id}`;
    try {
      await patchMutation.mutateAsync({
        path,
        body: joinLocaleNames(name, editLocaleRows, tenantDefaultLocale),
      });
      setMessage(kind === "type" ? a.uomTypeUpdated : a.uomUnitUpdated);
      cancelEdit();
    } catch {
      // Handled in patchMutation.onError
    }
  }

  function isEditing(kind: "type" | "unit", id: string): boolean {
    return editing?.kind === kind && editing.id === id;
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-1.5">
        <ModuleTitle title={a.uomTitle} helpSlug="admin" helpAnchor="uom" />
        <p className="text-ink-muted text-pretty leading-relaxed max-w-prose">{a.uomSubtitle}</p>
        <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
          {a.uomSameTypeRule}
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? (
        <p role="status" className="vp-success text-sm font-medium">
          {message}
        </p>
      ) : null}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          disabled={mutating}
          className="inline-flex items-center justify-center text-sm min-h-11 px-3 rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70 active:bg-teal-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-60"
          onClick={() => void seedDefaults()}
        >
          {a.uomSeedDefaults}
        </button>
      </div>

      <form onSubmit={(event) => void createType(event)} className="space-y-4 vp-panel">
        <p className="font-semibold tracking-tight">{a.uomCreateType}</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <FormField label={a.uomTypeCode} description={a.uomTypeCodeHelp}>
            <input
              name="code"
              required
              placeholder={a.uomTypeCode}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <FormField label={a.uomTypeNameDefault} description={defaultNameHelp}>
            <input
              name="name"
              required
              placeholder={a.uomTypeNameDefault}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <LocaleNameAddOns
            rows={createTypeLocaleRows}
            onChange={setCreateTypeLocaleRows}
            blockId={createTypeLocaleId}
            tenantDefaultLocale={tenantDefaultLocale}
          />
        </div>
        <button
          type="submit"
          disabled={mutating}
          className="vp-btn-primary px-4 py-2 text-sm min-h-11 disabled:opacity-60"
        >
          {a.uomCreateType}
        </button>
        {typeFeedback ? <FeedbackFlash tone={typeFeedback.tone} text={typeFeedback.text} /> : null}
      </form>

      <form onSubmit={(event) => void createUnit(event)} className="space-y-4 vp-panel">
        <p className="font-semibold tracking-tight">{a.uomCreateUnit}</p>
        <FormField label={a.uomSelectType} description={a.uomSelectTypeHelp}>
          <Select
            name="type_id"
            required
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="">{a.uomSelectType}</option>
            {types.map((type) => (
              <option key={type.id} value={type.id}>
                {type.code} — {uomDisplayName(type, locale)}
              </option>
            ))}
          </Select>
        </FormField>
        <div className="grid sm:grid-cols-2 gap-3">
          <FormField label={a.uomUnitCode} description={a.uomUnitCodeHelp}>
            <input
              name="code"
              required
              placeholder={a.uomUnitCode}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <FormField label={a.uomUnitNameDefault} description={defaultNameHelp}>
            <input
              name="name"
              required
              placeholder={a.uomUnitNameDefault}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <LocaleNameAddOns
            rows={createUnitLocaleRows}
            onChange={setCreateUnitLocaleRows}
            blockId={createUnitLocaleId}
            tenantDefaultLocale={tenantDefaultLocale}
          />
        </div>
        <button
          type="submit"
          disabled={mutating}
          className="vp-btn-primary px-4 py-2 text-sm min-h-11 disabled:opacity-60"
        >
          {a.uomCreateUnit}
        </button>
        {unitFeedback ? <FeedbackFlash tone={unitFeedback.tone} text={unitFeedback.text} /> : null}
      </form>

      <section className="vp-panel space-y-3">
        <p className="font-semibold tracking-tight">{a.uomTypesHeading}</p>
        {types.length === 0 ? (
          <p className="text-sm text-ink-muted">{a.uomTypesEmpty}</p>
        ) : null}
        <ul className="space-y-3 text-sm">
          {types.map((type) => {
            const rowEditing = isEditing("type", type.id);
            return (
              <li key={type.id} className="space-y-2 border-b border-line pb-3 last:border-0 last:pb-0">
                <div className="flex gap-3 justify-between items-start">
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-medium break-words text-ink">
                      {uomDisplayName(type, locale)}
                    </p>
                    <p className="text-xs text-ink-muted break-words">
                      <span className="code">{type.code}</span>
                    </p>
                    {formatLocaleNameSummary(type, tenantDefaultLocale) ? (
                      <p className="text-xs text-ink-muted break-words">
                        {formatLocaleNameSummary(type, tenantDefaultLocale)}
                      </p>
                    ) : null}
                  </div>
                  <NodeActions
                    busy={mutating}
                    isActive={type.is_active}
                    editing={rowEditing}
                    editLabel={a.uomEditLabels}
                    deactivateLabel={a.deactivate}
                    activateLabel={a.activate}
                    activeLabel={t.common.active}
                    inactiveLabel={t.common.inactive}
                    onEdit={() => (rowEditing ? cancelEdit() : startEditType(type))}
                    onDeactivate={() => void setTypeActive(type, false)}
                    onActivate={() => void setTypeActive(type, true)}
                  />
                </div>
                {rowEditing ? (
                  <div className="grid sm:grid-cols-2 gap-3 border-t border-line/70 pt-3 min-w-0">
                    <FormField label={a.uomTypeNameDefault} description={defaultNameHelp}>
                      <input
                        value={editName}
                        onChange={(event) => setEditName(event.target.value)}
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                      />
                    </FormField>
                    <LocaleNameAddOns
                      rows={editLocaleRows}
                      onChange={setEditLocaleRows}
                      blockId={editLocaleBlockId}
                      tenantDefaultLocale={tenantDefaultLocale}
                    />
                    <div className="flex flex-wrap gap-2 sm:col-span-2">
                      <button
                        type="button"
                        disabled={mutating || !editName.trim()}
                        className="vp-btn-primary px-3 py-2.5 w-full sm:w-fit min-h-11 disabled:opacity-60"
                        onClick={() => void saveLabels()}
                      >
                        {a.uomSaveLabels}
                      </button>
                      <button
                        type="button"
                        className="inline-flex items-center justify-center text-sm min-h-11 px-3 rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70 active:bg-teal-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal w-full sm:w-auto"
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

      <section className="vp-panel space-y-3">
        <p className="font-semibold tracking-tight">{a.uomUnitsHeading}</p>
        {units.length === 0 ? (
          <p className="text-sm text-ink-muted">{a.uomUnitsEmpty}</p>
        ) : null}
        <ul className="space-y-3 text-sm">
          {units.map((unit) => {
            const rowEditing = isEditing("unit", unit.id);
            return (
              <li key={unit.id} className="space-y-2 border-b border-line pb-3 last:border-0 last:pb-0">
                <div className="flex gap-3 justify-between items-start">
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-medium break-words text-ink">
                      {uomDisplayName(unit, locale)}
                    </p>
                    <p className="text-xs text-ink-muted break-words">
                      <span className="code">{unit.code}</span>
                      {` · ${unit.type_code}`}
                    </p>
                    {formatLocaleNameSummary(unit, tenantDefaultLocale) ? (
                      <p className="text-xs text-ink-muted break-words">
                        {formatLocaleNameSummary(unit, tenantDefaultLocale)}
                      </p>
                    ) : null}
                  </div>
                  <NodeActions
                    busy={mutating}
                    isActive={unit.is_active}
                    editing={rowEditing}
                    editLabel={a.uomEditLabels}
                    deactivateLabel={a.deactivate}
                    activateLabel={a.activate}
                    activeLabel={t.common.active}
                    inactiveLabel={t.common.inactive}
                    onEdit={() => (rowEditing ? cancelEdit() : startEditUnit(unit))}
                    onDeactivate={() => void setUnitActive(unit, false)}
                    onActivate={() => void setUnitActive(unit, true)}
                  />
                </div>
                {rowEditing ? (
                  <div className="grid sm:grid-cols-2 gap-3 border-t border-line/70 pt-3 min-w-0">
                    <FormField label={a.uomUnitNameDefault} description={defaultNameHelp}>
                      <input
                        value={editName}
                        onChange={(event) => setEditName(event.target.value)}
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                      />
                    </FormField>
                    <LocaleNameAddOns
                      rows={editLocaleRows}
                      onChange={setEditLocaleRows}
                      blockId={`${editLocaleBlockId}-unit`}
                      tenantDefaultLocale={tenantDefaultLocale}
                    />
                    <div className="flex flex-wrap gap-2 sm:col-span-2">
                      <button
                        type="button"
                        disabled={mutating || !editName.trim()}
                        className="vp-btn-primary px-3 py-2.5 w-full sm:w-fit min-h-11 disabled:opacity-60"
                        onClick={() => void saveLabels()}
                      >
                        {a.uomSaveLabels}
                      </button>
                      <button
                        type="button"
                        className="inline-flex items-center justify-center text-sm min-h-11 px-3 rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70 active:bg-teal-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal w-full sm:w-auto"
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
